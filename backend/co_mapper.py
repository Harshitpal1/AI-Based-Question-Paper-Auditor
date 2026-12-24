from __future__ import annotations

from backend.semantic import semantic_similarities


MODEL_LABEL = "sentence-transformers / TF-IDF fallback"


def map_question_to_outcomes(
    question: dict,
    outcomes: list[dict],
    *,
    threshold: float = 0.35,
    max_mappings: int = 3,
) -> tuple[list[dict], str]:
    """Rank actual supplied CO descriptions; never synthesize outcomes."""
    if not outcomes:
        raise ValueError("No Course Outcomes are available. Add the official CO codes and descriptions first.")
    if not 0 <= threshold <= 1:
        raise ValueError("Mapping threshold must be between 0 and 1.")
    question_text = str(question.get("question_text") or question.get("text") or "").strip()
    descriptions = [f"{outcome['code']}: {outcome['description']}" for outcome in outcomes]
    similarities, model_name = semantic_similarities(question_text, descriptions)
    ranked = sorted(zip(outcomes, similarities), key=lambda pair: pair[1], reverse=True)
    qualifying = [(outcome, score) for outcome, score in ranked if score >= threshold][:max_mappings]
    if not qualifying and ranked and ranked[0][1] > 0:
        qualifying = ranked[:1]
    mappings = [
        {
            "outcome_id": outcome["id"],
            "outcome_code": outcome["code"],
            "outcome_description": outcome["description"],
            "confidence": round(max(0.0, min(1.0, score)), 3),
            "rationale": f"Cosine similarity between the question and supplied outcome description: {score:.3f}.",
            "model_name": model_name,
            "verified": False,
        }
        for outcome, score in qualifying
    ]
    return mappings, model_name
