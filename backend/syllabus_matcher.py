from __future__ import annotations

import json

from backend.semantic import semantic_similarities


DEFAULT_COVERED_THRESHOLD = 0.55
DEFAULT_PARTIAL_THRESHOLD = 0.32


def flatten_syllabus_topics(units: list[dict]) -> list[dict]:
    topics: list[dict] = []

    def visit(unit: dict, nodes: list[dict], parent_path: list[str]) -> None:
        for node in nodes:
            path = [*parent_path, str(node.get("topic_name") or node.get("name") or "")]
            topics.append(
                {
                    "id": node.get("id"),
                    "unit_number": unit.get("unit_number", ""),
                    "unit_title": unit.get("unit_title", ""),
                    "topic_name": path[-1],
                    "topic_path": " > ".join(value for value in path if value),
                    "display": f"Unit {unit.get('unit_number', '')} {unit.get('unit_title', '')}: {' > '.join(path)}",
                }
            )
            visit(unit, node.get("subtopics", []), path)

    for unit in units:
        visit(unit, unit.get("topics", []), [])
    return topics


def analyze_syllabus_coverage(
    questions: list[dict],
    units: list[dict],
    *,
    covered_threshold: float = DEFAULT_COVERED_THRESHOLD,
    partial_threshold: float = DEFAULT_PARTIAL_THRESHOLD,
) -> tuple[list[dict], str]:
    if not 0 <= partial_threshold <= covered_threshold <= 1:
        raise ValueError("Coverage thresholds must satisfy 0 <= partial <= covered <= 1.")
    topics = flatten_syllabus_topics(units)
    if not topics:
        raise ValueError("The selected syllabus contains no extracted topics to compare.")
    results = []
    question_texts = [str(question.get("question_text") or question.get("text") or "") for question in questions]
    for topic in topics:
        topic_context = f"{topic['unit_title']}. Topic: {topic['topic_path']}"
        if question_texts:
            scored, model_name = semantic_similarities(topic_context, question_texts)
        else:
            scored, model_name = [], "no questions available"
        related = sorted(
            [
                {"question_id": int(question["id"]), "question_number": question.get("question_number", ""), "similarity": float(score)}
                for question, score in zip(questions, scored)
                if score >= partial_threshold
            ],
            key=lambda item: item["similarity"],
            reverse=True,
        )
        best = related[0]["similarity"] if related else 0.0
        if best >= covered_threshold:
            status = "Covered"
        elif best >= partial_threshold:
            status = "Partial"
        else:
            status = "Uncovered"
        if "TF-IDF" in model_name and status == "Covered":
            # Lexical fallback is not reliable enough to assert full semantic coverage.
            status = "Partial"
        rationale = (
            f"Best question/topic cosine similarity is {best:.3f}; "
            f"Covered threshold={covered_threshold:.2f}, Partial threshold={partial_threshold:.2f}. "
            "Coverage is based on topic-presence similarity, not syllabus weighting or depth."
        )
        results.append(
            {
                **topic,
                "coverage_status": status,
                "confidence": round(max(0.0, min(1.0, best)), 3),
                "rationale": rationale,
                "related_questions": related,
                "model_name": model_name,
            }
        )
    return results, model_name


def coverage_percentage(results: list[dict]) -> float | None:
    if not results:
        return None
    weights = {"Covered": 1.0, "Partial": 0.5, "Uncovered": 0.0}
    return round(100 * sum(weights.get(item["coverage_status"], 0) for item in results) / len(results), 1)


def persist_coverage(audit_record_id: int, results: list[dict], database) -> None:
    for item in results:
        if item.get("id") is None:
            continue
        database.save_coverage_result(
            audit_record_id,
            int(item["id"]),
            item["coverage_status"],
            item["confidence"],
            item["rationale"],
            [question["question_id"] for question in item["related_questions"]],
            item["model_name"],
        )
