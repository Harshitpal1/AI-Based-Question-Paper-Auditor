from __future__ import annotations

import json
import re
from typing import Callable

from backend.ai_provider import GeminiError, generate_json
from backend.semantic import semantic_similarities


_DIFFICULTY_LEVELS = ("Easy", "Medium", "Difficult")
_PROTOTYPES = {
    "Easy": "Requires direct recall or a single familiar operation with little reasoning and one concept.",
    "Medium": "Requires applying a known method through multiple steps or connecting a few familiar concepts.",
    "Difficult": "Requires substantial analysis, comparing alternatives, justifying decisions, designing a solution, or integrating several concepts.",
}
GEMINI_MODEL_LABEL = "Gemini API (self-reported confidence; uncalibrated)"


def _complexity_evidence(question: dict) -> tuple[float, list[str]]:
    text = str(question.get("question_text") or question.get("text") or "")
    evidence: list[str] = []
    reasoning = re.search(
        r"\b(compare|contrast|justify|prove|evaluate|design|develop|derive|analy[sz]e|optimi[sz]e|"
        r"construct|recommend|critique|multiple|trade[- ]?off)\b",
        text,
        re.I,
    )
    if reasoning:
        evidence.append("explicit reasoning/design task")
    concept_link = re.search(r"\b(and|versus|vs\.?|while|whereas|under|when)\b", text, re.I)
    if concept_link:
        evidence.append("relationship or condition to reason about")
    marks = question.get("marks")
    mark_signal = 0.0
    if isinstance(marks, (int, float)):
        mark_signal = min(1.0, max(0.0, (float(marks) - 2) / 8))
        evidence.append(f"{int(marks)} allocated mark(s)")
    reasoning_signal = 1.0 if reasoning else 0.0
    integration_signal = 1.0 if concept_link else 0.0
    return 0.40 * reasoning_signal + 0.25 * integration_signal + 0.35 * mark_signal, evidence


def classify_difficulty(question: dict) -> dict:
    text = str(question.get("question_text") or question.get("text") or "").strip()
    similarities, model_name = semantic_similarities(
        text,
        [f"{level}: {description}" for level, description in _PROTOTYPES.items()],
    )
    semantic_order = sorted(range(3), key=similarities.__getitem__, reverse=True)
    semantic_index = semantic_order[0]
    structural_score, evidence = _complexity_evidence(question)
    semantic_difficulty = semantic_index / 2
    combined = 0.68 * semantic_difficulty + 0.32 * structural_score
    index = 0 if combined < 0.34 else 1 if combined < 0.68 else 2
    label = _DIFFICULTY_LEVELS[index]
    top = sorted(similarities, reverse=True)
    margin = max(0.0, top[0] - top[1]) if len(top) > 1 else 0.0
    confidence = min(0.72, max(0.30, 0.40 + margin + abs(combined - (0.34 if index == 0 else 0.68 if index == 1 else 1.0)) * 0.15))
    if "TF-IDF" in model_name:
        confidence = min(confidence, 0.55)
    rationale = (
        f"Prototype similarity and task-structure estimate: semantic tier={_DIFFICULTY_LEVELS[semantic_index]}, "
        f"combined score={combined:.2f} (Easy < 0.34; Medium < 0.68; otherwise Difficult). "
        f"Evidence: {', '.join(evidence) if evidence else 'no explicit structural signal'}."
    )
    return {
        "question_id": question["id"],
        "question_number": question.get("question_number", ""),
        "predicted_label": label,
        "confidence": round(confidence, 3),
        "rationale": rationale,
        "model_name": f"{model_name} + task-structure heuristic",
        "verified": False,
    }


def classify_difficulties(
    questions: list[dict],
    *,
    use_gemini: bool = False,
    gemini_call: Callable[[str], object] = generate_json,
) -> tuple[list[dict], str | None]:
    if not use_gemini or not questions:
        return [classify_difficulty(question) for question in questions], None

    prompt = (
        "Rate each assessment question's required difficulty as Easy, Medium, or Difficult. "
        "Judge cognitive reasoning, number of concepts, analytical steps and computational effort; "
        "do not infer difficulty from question length alone. Return JSON exactly as "
        '{"classifications":[{"question_id":integer,"difficulty":"Easy|Medium|Difficult",'
        '"confidence":0.0,"rationale":"..."}]}. Confidence is an uncalibrated estimate. Questions: '
        + json.dumps(
            [
                {"question_id": q["id"], "question_number": q.get("question_number"), "question": q.get("question_text", ""), "marks": q.get("marks")}
                for q in questions
            ],
            ensure_ascii=False,
        )
    )
    try:
        response = gemini_call(prompt)
        items = response.get("classifications") if isinstance(response, dict) else None
        expected = {int(question["id"]) for question in questions}
        if not isinstance(items, list):
            raise GeminiError("Gemini did not return a classifications array.")
        results = []
        for item in items:
            if (
                not isinstance(item, dict)
                or item.get("question_id") not in expected
                or item.get("difficulty") not in _DIFFICULTY_LEVELS
                or isinstance(item.get("confidence"), bool)
                or not isinstance(item.get("confidence"), (int, float))
                or not 0 <= item["confidence"] <= 1
                or not isinstance(item.get("rationale"), str)
                or not item["rationale"].strip()
            ):
                raise GeminiError("Gemini returned an invalid difficulty result.")
            results.append(
                {
                    "question_id": item["question_id"],
                    "predicted_label": item["difficulty"],
                    "confidence": float(item["confidence"]),
                    "rationale": item["rationale"].strip(),
                    "model_name": GEMINI_MODEL_LABEL,
                    "verified": False,
                }
            )
        if {int(result["question_id"]) for result in results} != expected or len(results) != len(expected):
            raise GeminiError("Gemini returned missing or duplicate question results.")
        by_id = {int(result["question_id"]): result for result in results}
        return [by_id[int(question["id"])] for question in questions], None
    except (GeminiError, TypeError, ValueError, AttributeError) as error:
        local, _ = classify_difficulties(questions)
        return local, str(error)
