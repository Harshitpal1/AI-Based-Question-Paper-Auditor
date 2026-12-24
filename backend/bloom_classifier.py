from __future__ import annotations

import json
import re
from typing import Callable

from backend.ai_provider import GeminiError, generate_json
from backend.semantic import semantic_similarities


BLOOM_LEVELS = ("Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create")
_DESCRIPTIONS = {
    "Remember": "Recall or identify a fact, definition, term, formula, or previously learned information.",
    "Understand": "Explain, summarize, interpret, classify, or describe the meaning of a concept.",
    "Apply": "Use a known method, rule, algorithm, formula, or procedure to solve a problem or produce a result.",
    "Analyze": "Break information into parts, compare structures, trace behavior, distinguish causes, or infer relationships.",
    "Evaluate": "Judge, justify, assess, defend a choice, or critique an approach using explicit criteria.",
    "Create": "Design, construct, formulate, develop, or propose a new solution, model, system, or plan.",
}
GEMINI_MODEL_LABEL = "Gemini API (self-reported confidence; uncalibrated)"


def _fallback(question: dict) -> dict:
    text = str(question.get("question_text") or question.get("text") or "").strip()
    scores, model_name = semantic_similarities(
        text,
        [f"{level}: {description}" for level, description in _DESCRIPTIONS.items()],
    )
    index = max(range(len(scores)), key=scores.__getitem__)
    ordered = sorted(scores, reverse=True)
    margin = max(0.0, ordered[0] - (ordered[1] if len(ordered) > 1 else 0.0))
    confidence = min(0.75, max(0.30, 0.38 + margin))
    if "TF-IDF" in model_name:
        confidence = min(0.58, confidence)
    return {
        "question_id": question["id"],
        "question_number": question.get("question_number", ""),
        "predicted_label": BLOOM_LEVELS[index],
        "confidence": round(confidence, 3),
        "rationale": (
            f"Selected by similarity to the Bloom descriptor: {_DESCRIPTIONS[BLOOM_LEVELS[index]]} "
            f"Top prototype cosine={scores[index]:.3f}; scores are not calibrated and require review."
        ),
        "model_name": model_name,
        "verified": False,
    }


def _parse_gemini_result(item: dict, expected_ids: set[int]) -> dict:
    question_id = item.get("question_id")
    label = item.get("bloom_level")
    confidence = item.get("confidence")
    rationale = item.get("rationale")
    if question_id not in expected_ids or label not in BLOOM_LEVELS:
        raise GeminiError("Gemini returned an unknown question ID or Bloom level.")
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
        raise GeminiError("Gemini returned an invalid confidence score.")
    if not isinstance(rationale, str) or not rationale.strip():
        raise GeminiError("Gemini omitted the classification rationale.")
    return {
        "question_id": question_id,
        "predicted_label": label,
        "confidence": float(confidence),
        "rationale": rationale.strip(),
        "model_name": GEMINI_MODEL_LABEL,
        "verified": False,
    }


def classify_questions(
    questions: list[dict],
    *,
    use_gemini: bool = False,
    gemini_call: Callable[[str], object] = generate_json,
) -> tuple[list[dict], str | None]:
    """Classify a batch; if Gemini fails, use local descriptor similarity."""
    if not questions:
        return [], None
    if use_gemini:
        prompt_items = [
            {"question_id": question["id"], "question_number": question.get("question_number"), "question": question.get("question_text", question.get("text", ""))}
            for question in questions
        ]
        prompt = (
            "Classify each assessment question by the highest cognitive process it requires, not by an isolated verb. "
            "Use the six revised Bloom levels: Remember, Understand, Apply, Analyze, Evaluate, Create. "
            "Consider the full task and context, not only its wording. Return JSON exactly as "
            '{"classifications":[{"question_id":integer,"bloom_level":"...","confidence":0.0,"rationale":"..."}]}. '
            "Confidence is your estimate, not a calibrated probability. Input: "
            + json.dumps(prompt_items, ensure_ascii=False)
        )
        try:
            response = gemini_call(prompt)
            items = response.get("classifications") if isinstance(response, dict) else None
            expected = {int(question["id"]) for question in questions}
            if not isinstance(items, list):
                raise GeminiError("Gemini did not return a classifications array.")
            parsed = [_parse_gemini_result(item, expected) for item in items if isinstance(item, dict)]
            by_id = {int(item["question_id"]): item for item in parsed}
            if set(by_id) != expected or len(parsed) != len(expected):
                raise GeminiError("Gemini returned missing or duplicate question results.")
            return [by_id[int(question["id"])] for question in questions], None
        except GeminiError as error:
            failure = str(error)
        except (TypeError, ValueError, AttributeError) as error:
            failure = f"Gemini response validation failed: {error}"
        else:
            failure = None
    else:
        failure = None

    return [_fallback(question) for question in questions], failure


def validate_manual_label(label: str) -> str:
    if label not in BLOOM_LEVELS:
        raise ValueError(f"Bloom level must be one of: {', '.join(BLOOM_LEVELS)}.")
    return label
