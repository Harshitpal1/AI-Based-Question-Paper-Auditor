from __future__ import annotations

import json

from backend.syllabus_matcher import coverage_percentage
from database import db


def build_audit_report_data(audit_id: int) -> dict:
    audit = next((item for item in db.list_audits() if item["audit_id"] == audit_id), None)
    if not audit:
        raise ValueError("The selected audit record does not exist.")
    questions = db.list_audit_questions(audit_id)
    question_numbers = {int(question["id"]): question["question_number"] for question in questions}
    coverage = db.list_coverage_results(audit_id)
    for item in coverage:
        item["related_question_numbers"] = [
            question_numbers[question_id]
            for question_id in item["related_question_ids"]
            if question_id in question_numbers
        ]
    return {
        "audit": audit,
        "questions": questions,
        "bloom": db.list_question_analyses(audit_id, "bloom"),
        "difficulty": db.list_question_analyses(audit_id, "difficulty"),
        "co_mappings": db.list_question_co_mappings(audit_id),
        "coverage": coverage,
        "coverage_percentage": coverage_percentage(coverage),
        "duplicate_groups": db.list_similarity_groups(audit_id),
        "analysis_runs": db.list_analysis_runs(audit_id),
    }


def persist_audit_summary(audit_id: int, data: dict) -> None:
    summary = {
        "question_count": len(data["questions"]),
        "bloom_count": len(data["bloom"]),
        "difficulty_count": len(data["difficulty"]),
        "co_mapping_count": len(data["co_mappings"]),
        "coverage_percentage": data["coverage_percentage"],
        "uncovered_topics": [item["topic_name"] for item in data["coverage"] if item["coverage_status"] == "Uncovered"],
        "repeated_candidate_groups": len(data["duplicate_groups"]),
        "analysis_run_ids": [item["id"] for item in data["analysis_runs"]],
    }
    db.save_audit_result(audit_id, "phase3_summary", summary)


def stored_audit_summary(audit_id: int) -> dict | None:
    for result in db.get_audit_results(audit_id):
        if result["result_type"] == "phase3_summary":
            return result["result"]
    return None
