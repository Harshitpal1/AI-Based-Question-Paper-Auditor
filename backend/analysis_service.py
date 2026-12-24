from __future__ import annotations

from backend.bloom_classifier import classify_questions
from backend.co_mapper import map_question_to_outcomes
from backend.difficulty_classifier import classify_difficulties
from backend.duplicate_detector import detect_repeated_questions
from backend.syllabus_matcher import (
    analyze_syllabus_coverage,
    coverage_percentage,
    flatten_syllabus_topics,
)
from database import db


def _questions(audit_id: int) -> list[dict]:
    questions = db.list_audit_questions(audit_id)
    if not questions:
        raise ValueError("This audit has no extracted questions to analyze.")
    return questions


def _run_is_complete(audit_id: int, analysis_type: str, expected: int) -> list[dict] | None:
    previous = db.list_question_analyses(audit_id, analysis_type)
    return previous if len(previous) == expected else None


def run_bloom_analysis(audit_id: int, *, use_gemini: bool = False, force: bool = False) -> dict:
    questions = _questions(audit_id)
    existing = _run_is_complete(audit_id, "bloom", len(questions))
    if existing is not None and not force:
        return {"results": existing, "cached": True, "warning": None}

    previous = {int(row["question_id"]): row for row in (existing or db.list_question_analyses(audit_id, "bloom"))}
    pending = [
        question for question in questions
        if not (previous.get(int(question["id"])) and previous[int(question["id"])]["verified"])
    ]
    predicted, warning = classify_questions(pending, use_gemini=use_gemini)
    by_id = {int(item["question_id"]): item for item in predicted}
    model_names = set()
    for question in questions:
        question_id = int(question["id"])
        if question_id in by_id:
            result = by_id[question_id]
            db.save_question_analysis(
                question_id, "bloom", result["predicted_label"], result["confidence"],
                result["rationale"], result["model_name"], False,
            )
            model_names.add(result["model_name"])
    stored = db.list_question_analyses(audit_id, "bloom")
    models = sorted(model_names) or sorted({row["model_name"] for row in stored})
    db.create_analysis_run(
        audit_id, "bloom", "; ".join(models) or "cached", "completed",
        {"question_count": len(questions), "gemini_fallback": warning},
    )
    return {"results": stored, "cached": False, "warning": warning}


def save_bloom_correction(question_id: int, label: str, verified: bool = True) -> None:
    valid_labels = {"Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create"}
    if label not in valid_labels:
        raise ValueError("The selected Bloom level is not valid.")
    existing = _find_question_analysis(question_id, "bloom")
    if existing is None:
        raise ValueError("Run Bloom classification before correcting a question.")
    db.save_question_analysis(
        question_id, "bloom", label, existing["confidence"],
        "Manually verified or corrected by the reviewer.", "manual correction", verified,
    )


def _find_question_analysis(question_id: int, analysis_type: str) -> dict | None:
    for audit in db.list_audits():
        for analysis in db.list_question_analyses(audit["audit_id"], analysis_type):
            if int(analysis["question_id"]) == question_id:
                return analysis
    return None


def run_co_mapping(audit_id: int, *, threshold: float = 0.35, force: bool = False) -> dict:
    questions = _questions(audit_id)
    audits = {item["audit_id"]: item for item in db.list_audits()}
    audit = audits.get(audit_id)
    if not audit:
        raise ValueError("The selected audit record does not exist.")
    outcomes = db.list_course_outcomes(audit["subject_id"])
    if not outcomes:
        raise ValueError("No official Course Outcomes are available. Add their actual codes and descriptions first.")

    cached = db.list_question_co_mappings(audit_id)
    reviewed = db.list_question_co_reviews(audit_id)
    review_by_question = {int(item["question_id"]): item for item in reviewed}
    question_ids = {int(question["id"]) for question in questions}
    if question_ids == set(review_by_question) and not force:
        return {"results": cached, "cached": True}

    existing_by_question: dict[int, list[dict]] = {}
    for item in cached:
        existing_by_question.setdefault(int(item["question_id"]), []).append(item)
    model_names = set()
    for question in questions:
        question_id = int(question["id"])
        prior = existing_by_question.get(question_id, [])
        if review_by_question.get(question_id, {}).get("verified"):
            continue
        mappings, model_name = map_question_to_outcomes(question, outcomes, threshold=threshold)
        db.replace_question_co_mappings(
            question_id,
            [
                {
                    **mapping,
                    "model_name": mapping["model_name"],
                    "verified": False,
                }
                for mapping in mappings
            ],
        )
        db.save_question_co_review(question_id, False)
        model_names.add(model_name)
    stored = db.list_question_co_mappings(audit_id)
    db.create_analysis_run(
        audit_id, "co_mapping", "; ".join(sorted(model_names)) or "manual/cached", "completed",
        {"question_count": len(questions), "outcome_count": len(outcomes), "threshold": threshold},
    )
    return {"results": stored, "cached": False}


def save_co_corrections(audit_id: int, corrections: dict[int, list[str]]) -> None:
    audits = {item["audit_id"]: item for item in db.list_audits()}
    audit = audits.get(audit_id)
    if not audit:
        raise ValueError("The selected audit record does not exist.")
    outcomes = db.list_course_outcomes(audit["subject_id"])
    outcome_by_code = {item["code"]: item for item in outcomes}
    questions = {int(question["id"]): question for question in _questions(audit_id)}
    for question_id, codes in corrections.items():
        if question_id not in questions:
            raise ValueError("A correction references a question outside the selected audit.")
        unknown = set(codes) - outcome_by_code.keys()
        if unknown:
            raise ValueError(f"Unknown course outcome(s): {', '.join(sorted(unknown))}.")
        db.replace_question_co_mappings(
            question_id,
            [
                {
                    "outcome_id": outcome_by_code[code]["id"],
                    "confidence": 1.0,
                    "rationale": "Manually verified or corrected by the reviewer.",
                    "model_name": "manual correction",
                    "verified": True,
                }
                for code in codes
            ],
        )
        db.save_question_co_review(question_id, True)


def _selected_syllabus(audit: dict, syllabus_document_id: int | None = None) -> dict:
    syllabi = db.list_subject_syllabi(audit["subject_id"])
    if not syllabi:
        raise ValueError("No syllabus is stored for this subject. Upload a syllabus PDF first.")
    selected_id = syllabus_document_id or int(syllabi[0]["document_id"])
    syllabus = db.get_syllabus(selected_id)
    if syllabus is None or int(syllabus["subject_id"]) != int(audit["subject_id"]):
        raise ValueError("The selected syllabus is not associated with this audit's subject.")
    return syllabus


def run_coverage_analysis(
    audit_id: int,
    *,
    syllabus_document_id: int | None = None,
    covered_threshold: float = 0.55,
    partial_threshold: float = 0.32,
    force: bool = False,
) -> dict:
    audit = next((item for item in db.list_audits() if item["audit_id"] == audit_id), None)
    if not audit:
        raise ValueError("The selected audit record does not exist.")
    syllabus = _selected_syllabus(audit, syllabus_document_id)
    topics = flatten_syllabus_topics(syllabus["units"])
    questions = _questions(audit_id)
    existing = db.list_coverage_results(audit_id)
    previous_runs = db.list_analysis_runs(audit_id)
    previous_run = next((item for item in previous_runs if item["analysis_type"] == "syllabus_coverage"), None)
    previous_details = previous_run["details"] if previous_run else {}
    same_configuration = (
        int(previous_details.get("syllabus_document_id", -1)) == int(syllabus["document_id"])
        and float(previous_details.get("covered_threshold", -1)) == covered_threshold
        and float(previous_details.get("partial_threshold", -1)) == partial_threshold
        and {int(item["id"]) for item in topics} == {int(row["syllabus_topic_id"]) for row in existing}
    ) if topics else False
    if existing and same_configuration and not force:
        return {
            "results": existing,
            "cached": True,
            "coverage_percentage": coverage_percentage(existing),
            "syllabus": syllabus,
        }

    results, model_name = analyze_syllabus_coverage(
        questions, syllabus["units"],
        covered_threshold=covered_threshold,
        partial_threshold=partial_threshold,
    )
    db.replace_coverage_results(audit_id, results)
    db.create_analysis_run(
        audit_id, "syllabus_coverage", model_name, "completed",
        {
            "syllabus_document_id": syllabus["document_id"],
            "topic_count": len(results),
            "covered_threshold": covered_threshold,
            "partial_threshold": partial_threshold,
        },
    )
    stored = db.list_coverage_results(audit_id)
    return {
        "results": stored,
        "cached": False,
        "coverage_percentage": coverage_percentage(stored),
        "syllabus": syllabus,
    }


def run_difficulty_analysis(audit_id: int, *, use_gemini: bool = False, force: bool = False) -> dict:
    questions = _questions(audit_id)
    existing = _run_is_complete(audit_id, "difficulty", len(questions))
    if existing is not None and not force:
        return {"results": existing, "cached": True, "warning": None}
    previous = {int(row["question_id"]): row for row in (existing or db.list_question_analyses(audit_id, "difficulty"))}
    pending = [
        question for question in questions
        if not (previous.get(int(question["id"])) and previous[int(question["id"])]["verified"])
    ]
    predictions, warning = classify_difficulties(pending, use_gemini=use_gemini)
    model_names = set()
    for result in predictions:
        db.save_question_analysis(
            int(result["question_id"]), "difficulty", result["predicted_label"],
            result["confidence"], result["rationale"], result["model_name"], False,
        )
        model_names.add(result["model_name"])
    stored = db.list_question_analyses(audit_id, "difficulty")
    db.create_analysis_run(
        audit_id, "difficulty", "; ".join(sorted(model_names)) or "cached", "completed",
        {"question_count": len(questions), "gemini_fallback": warning},
    )
    return {"results": stored, "cached": False, "warning": warning}


def save_difficulty_correction(question_id: int, label: str, verified: bool = True) -> None:
    if label not in {"Easy", "Medium", "Difficult"}:
        raise ValueError("Difficulty must be Easy, Medium, or Difficult.")
    existing = _find_question_analysis(question_id, "difficulty")
    if existing is None:
        raise ValueError("Run difficulty analysis before correcting a question.")
    db.save_question_analysis(
        question_id, "difficulty", label, existing["confidence"],
        "Manually verified or corrected by the reviewer.", "manual correction", verified,
    )


def run_duplicate_analysis(audit_id: int, *, threshold: float = 0.78, force: bool = False) -> dict:
    audit = next((item for item in db.list_audits() if item["audit_id"] == audit_id), None)
    if not audit:
        raise ValueError("The selected audit record does not exist.")
    if not 0 <= threshold <= 1:
        raise ValueError("Similarity threshold must be between 0 and 1.")
    existing = db.list_similarity_groups(audit_id)
    if existing and all(abs(float(item["threshold"]) - threshold) < 1e-9 for item in existing) and not force:
        return {"groups": existing, "cached": True}
    questions = db.list_subject_questions(audit["subject_id"])
    groups, model_name = detect_repeated_questions(questions, threshold=threshold)
    db.replace_similarity_groups(audit_id, groups, threshold, model_name)
    db.create_analysis_run(
        audit_id, "repeated_questions", model_name, "completed",
        {"question_count": len(questions), "threshold": threshold, "candidate_group_count": len(groups)},
    )
    return {"groups": db.list_similarity_groups(audit_id), "cached": False}


def run_full_analysis(audit_id: int, *, use_gemini: bool = False, force: bool = False) -> dict:
    bloom = run_bloom_analysis(audit_id, use_gemini=use_gemini, force=force)
    difficulty = run_difficulty_analysis(audit_id, use_gemini=use_gemini, force=force)
    co_result = None
    coverage = None
    co_error = coverage_error = None
    try:
        co_result = run_co_mapping(audit_id, force=force)
    except ValueError as error:
        co_error = str(error)
    try:
        coverage = run_coverage_analysis(audit_id, force=force)
    except ValueError as error:
        coverage_error = str(error)
    duplicates = run_duplicate_analysis(audit_id, force=force)
    result = {
        "bloom": bloom,
        "difficulty": difficulty,
        "co_mapping": co_result,
        "co_error": co_error,
        "coverage": coverage,
        "coverage_error": coverage_error,
        "duplicates": duplicates,
    }
    from backend.audit_report import build_audit_report_data, persist_audit_summary

    persist_audit_summary(audit_id, build_audit_report_data(audit_id))
    return result
