import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.ai_provider import GeminiError
from backend.analysis_service import (
    run_bloom_analysis,
    run_co_mapping,
    run_coverage_analysis,
    run_difficulty_analysis,
    run_full_analysis,
    save_bloom_correction,
    save_co_corrections,
)
from backend.audit_report import build_audit_report_data
from backend.bloom_classifier import BLOOM_LEVELS, classify_questions
from backend.co_mapper import map_question_to_outcomes
from backend.difficulty_classifier import classify_difficulty, classify_difficulties
from backend.duplicate_detector import detect_repeated_questions
from backend.report_generator import generate_audit_pdf
from backend.syllabus_matcher import analyze_syllabus_coverage, coverage_percentage
from database import db
from pages.audit_report import _report_cover_html
from utils.document_workflow import process_uploaded_document


class AIAnalysisTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temporary_directory.name) / "analysis.sqlite3"
        db.initialize_database(self.db_path)
        self.original_db_path = db.DB_PATH
        db.DB_PATH = self.db_path
        subject = db.create_subject("Test subject")
        document, _ = db.create_document(
            subject_id=subject["id"], document_type="question_paper",
            filename="exam.pdf", sha256="test-paper", status="processed",
            db_path=self.db_path,
        )
        self.audit = db.create_audit_record(subject["id"], document["id"], "exam.pdf", "processed")
        db.save_questions(
            document["id"],
            [
                {"question_number": "Q1", "text": "Define a binary tree.", "marks": 2, "position": 1},
                {"question_number": "Q2", "text": "Explain a binary tree.", "marks": 4, "position": 2},
                {"question_number": "Q3", "text": "Design a balanced binary tree structure.", "marks": 8, "position": 3},
            ],
        )

    def tearDown(self):
        db.DB_PATH = self.original_db_path
        self.temporary_directory.cleanup()

    def test_bloom_fallback_returns_valid_level_confidence_and_rationale(self):
        question = {"id": 9, "question_number": "Q1", "question_text": "Explain the relationship between two algorithms."}
        results, warning = classify_questions([question], use_gemini=False)
        self.assertIsNone(warning)
        self.assertIn(results[0]["predicted_label"], BLOOM_LEVELS)
        self.assertGreaterEqual(results[0]["confidence"], 0)
        self.assertLessEqual(results[0]["confidence"], 1)
        self.assertIn("similarity", results[0]["rationale"].lower())

    def test_bloom_gemini_response_is_validated_and_failure_falls_back(self):
        questions = [{"id": 1, "question_number": "Q1", "question_text": "Explain hashing."}]
        good = lambda _: {"classifications": [{"question_id": 1, "bloom_level": "Understand", "confidence": 0.8, "rationale": "Requires explaining meaning."}]}
        results, warning = classify_questions(questions, use_gemini=True, gemini_call=good)
        self.assertIsNone(warning)
        self.assertEqual(results[0]["predicted_label"], "Understand")
        bad = lambda _: (_ for _ in ()).throw(GeminiError("rate limit reached"))
        fallback, warning = classify_questions(questions, use_gemini=True, gemini_call=bad)
        self.assertTrue(warning)
        self.assertIn(fallback[0]["predicted_label"], BLOOM_LEVELS)
        self.assertNotEqual(fallback[0]["model_name"], "Gemini API (self-reported confidence; uncalibrated)")

    def test_manual_bloom_correction_survives_forced_reanalysis(self):
        run_bloom_analysis(self.audit["id"])
        question_id = db.list_audit_questions(self.audit["id"])[0]["id"]
        save_bloom_correction(question_id, "Evaluate")
        rerun = run_bloom_analysis(self.audit["id"], force=True)
        corrected = next(item for item in rerun["results"] if item["question_id"] == question_id)
        self.assertEqual(corrected["predicted_label"], "Evaluate")
        self.assertTrue(corrected["verified"])

    def test_editing_a_question_invalidates_its_stale_analysis_snapshot(self):
        run_full_analysis(self.audit["id"])
        question = db.list_audit_questions(self.audit["id"])[0]
        db.update_question(
            question["id"], question["question_number"], "Describe an updated tree question.",
            question["marks"], question["parent_question_number"],
        )
        self.assertEqual(db.list_question_analyses(self.audit["id"], "bloom"), [])
        self.assertEqual(db.list_question_analyses(self.audit["id"], "difficulty"), [])
        self.assertTrue(all(run["status"] == "superseded" for run in db.list_analysis_runs(self.audit["id"])))

    def test_end_to_end_pdf_to_saved_report_and_history_after_reinitialization(self):
        import pymupdf

        def make_pdf(text):
            document = pymupdf.open()
            document.new_page().insert_textbox(pymupdf.Rect(72, 72, 525, 735), text)
            content = document.tobytes()
            document.close()
            return content

        paper_pdf = make_pdf(
            "Q1. Explain binary tree traversal methods. [4 marks]\n"
            "Q2. Compare depth first and breadth first traversal methods. [6 marks]\n"
            "Q3. Design a traversal method for an input binary tree. [8 marks]\n"
            "Q4. Explain binary tree traversal methods. [4 marks]"
        )
        syllabus_pdf = make_pdf(
            "Subject: Data Structures\n"
            "CO1: Apply tree operations to solve a problem.\n"
            "CO2: Analyze traversal complexity.\n"
            "UNIT I: Trees\n- Binary trees\n- Traversal"
        )
        paper = process_uploaded_document("synthetic-exam.pdf", paper_pdf, "question_paper", "Data Structures")
        syllabus = process_uploaded_document("synthetic-syllabus.pdf", syllabus_pdf, "syllabus")
        audit_id = paper["audit"]["id"]
        questions = db.list_audit_questions(audit_id)
        self.assertEqual(len(questions), 4)
        db.update_question(
            questions[2]["id"], questions[2]["question_number"],
            "Design and justify a traversal method for an input binary tree.",
            questions[2]["marks"], questions[2]["parent_question_number"],
        )

        bloom = run_bloom_analysis(audit_id)
        outcomes = db.list_course_outcomes(paper["audit"]["subject_id"])
        self.assertEqual({item["code"] for item in outcomes}, {"CO1", "CO2"})
        co = run_co_mapping(audit_id)
        save_co_corrections(audit_id, {questions[0]["id"]: ["CO1"]})
        coverage = run_coverage_analysis(audit_id)
        difficulty = run_difficulty_analysis(audit_id)
        self.assertEqual(len(difficulty["results"]), 4)
        self.assertEqual(len(bloom["results"]), 4)
        self.assertTrue(co["results"])
        self.assertEqual(coverage["syllabus"]["document_id"], syllabus["document"]["id"])

        duplicate = run_full_analysis(audit_id)
        self.assertTrue(duplicate["duplicates"]["groups"])
        data = build_audit_report_data(audit_id)
        self.assertEqual(len(data["questions"]), 4)
        self.assertIsNotNone(data["coverage_percentage"])
        from backend.report_generator import generate_audit_pdf
        pdf = generate_audit_pdf(data)
        with pymupdf.open(stream=pdf, filetype="pdf") as report:
            report_text = "\n".join(page.get_text() for page in report)
        self.assertIn("OVERALL AUDIT SUMMARY", report_text)
        self.assertIn("Q1 (4 marks):", report_text)

        db.initialize_database(self.db_path)
        self.assertEqual(
            {item["audit_id"] for item in db.list_audits()},
            {self.audit["id"], audit_id},
        )
        self.assertEqual(len(db.list_audit_questions(audit_id)), 4)
        self.assertTrue(db.list_question_analyses(audit_id, "bloom"))
        self.assertTrue(any(item["verified"] for item in db.list_question_co_mappings(audit_id)))
        self.assertTrue(db.get_audit_results(audit_id))

    def test_co_mapping_requires_official_outcome_and_supports_multiple_matches(self):
        question = {"id": 1, "question_text": "Analyze graph traversal and shortest paths."}
        with self.assertRaisesRegex(ValueError, "No Course Outcomes"):
            map_question_to_outcomes(question, [])
        outcomes = [
            {"id": 1, "code": "CO1", "description": "Analyze graph algorithms and traversal."},
            {"id": 2, "code": "CO2", "description": "Implement shortest path algorithms."},
        ]
        with patch("backend.co_mapper.semantic_similarities", return_value=([0.81, 0.74], "test embedding")):
            mapped, _ = map_question_to_outcomes(question, outcomes, threshold=0.6)
        self.assertEqual({item["outcome_code"] for item in mapped}, {"CO1", "CO2"})

    def test_manual_empty_co_mapping_is_persisted_and_not_overwritten(self):
        db.save_course_outcome(
            self.audit["subject_id"], "CO1", "Analyze tree algorithms.", db_path=self.db_path
        )
        with patch("backend.co_mapper.semantic_similarities", return_value=([0.8], "test model")):
            run_co_mapping(self.audit["id"], threshold=0.3)
            question_id = db.list_audit_questions(self.audit["id"])[0]["id"]
            save_co_corrections(self.audit["id"], {question_id: []})
            run_co_mapping(self.audit["id"], threshold=0.3, force=True)
        review = next(
            item for item in db.list_question_co_reviews(self.audit["id"])
            if item["question_id"] == question_id
        )
        self.assertTrue(review["verified"])
        self.assertFalse(any(item["question_id"] == question_id for item in db.list_question_co_mappings(self.audit["id"])))
        self.assertTrue(run_co_mapping(self.audit["id"])["cached"])

    def test_syllabus_coverage_status_and_explainable_score(self):
        units = [
            {
                "unit_number": "I", "unit_title": "Graphs",
                "topics": [
                    {"id": 5, "topic_name": "Traversal", "subtopics": []},
                    {"id": 6, "topic_name": "Minimum spanning trees", "subtopics": []},
                    {"id": 7, "topic_name": "Network flow", "subtopics": []},
                ],
            }
        ]
        questions = [
            {"id": 1, "question_number": "Q1", "question_text": "Explain graph traversal."},
            {"id": 2, "question_number": "Q2", "question_text": "Apply breadth first search."},
        ]
        with patch(
            "backend.syllabus_matcher.semantic_similarities",
            side_effect=[([0.8, 0.2], "test embedding"), ([0.4, 0.1], "test embedding"), ([0.1, 0.1], "test embedding")],
        ):
            results, _ = analyze_syllabus_coverage(questions, units)
        self.assertEqual([item["coverage_status"] for item in results], ["Covered", "Partial", "Uncovered"])
        self.assertEqual(coverage_percentage(results), 50.0)
        self.assertIn("threshold", results[0]["rationale"])

    def test_difficulty_uses_reasoning_context_and_marks(self):
        simple = classify_difficulty({"id": 1, "question_text": "State one tree property.", "marks": 1})
        complex_result = classify_difficulty({"id": 2, "question_text": "Design and justify a balanced tree algorithm for this workload.", "marks": 10})
        self.assertIn(simple["predicted_label"], {"Easy", "Medium", "Difficult"})
        self.assertIn(complex_result["predicted_label"], {"Easy", "Medium", "Difficult"})
        self.assertIn("task-structure", complex_result["model_name"])
        self.assertIn("Evidence:", complex_result["rationale"])

    def test_difficulty_gemini_invalid_response_falls_back(self):
        questions = [{"id": 1, "question_number": "Q1", "question_text": "Compare two sorting methods.", "marks": 4}]
        results, warning = classify_difficulties(
            questions,
            use_gemini=True,
            gemini_call=lambda _: {"classifications": []},
        )
        self.assertTrue(warning)
        self.assertEqual(len(results), 1)
        self.assertNotEqual(results[0]["model_name"], "Gemini API (self-reported confidence; uncalibrated)")

    def test_exact_and_semantic_duplicate_detection_keeps_review_flag(self):
        questions = [
            {"id": 1, "question_number": "Q1", "paper": "paper-a.pdf", "question_text": "Define graph traversal.", "position": 1},
            {"id": 2, "question_number": "Q2", "paper": "paper-b.pdf", "question_text": "Define graph traversal!", "position": 1},
            {"id": 3, "question_number": "Q3", "paper": "paper-c.pdf", "question_text": "Explain graph traversal.", "position": 1},
        ]
        groups, model = detect_repeated_questions(questions, threshold=0.2)
        self.assertEqual(groups[0]["match_type"], "Exact duplicate")
        self.assertTrue(all(group["review_required"] for group in groups))
        self.assertTrue(model)
        self.assertGreaterEqual(len(groups), 1)

    def test_semantic_duplicate_candidates_are_not_exact_matches(self):
        questions = [
            {"id": 1, "question_number": "Q1", "paper": "paper-a.pdf", "question_text": "Explain graph traversal using breadth first search algorithm."},
            {"id": 2, "question_number": "Q2", "paper": "paper-b.pdf", "question_text": "Describe graph traversal using depth first search algorithm."},
        ]
        groups, _ = detect_repeated_questions(questions, threshold=0.25)
        self.assertTrue(any(group["match_type"] == "Semantic candidate" for group in groups))

    def test_coverage_cache_invalidates_when_threshold_changes(self):
        syllabus_document, _ = db.create_document(
            subject_id=self.audit["subject_id"], document_type="syllabus",
            filename="syllabus.pdf", sha256="test-syllabus", status="processed",
            db_path=self.db_path,
        )
        db.save_syllabus(
            syllabus_document["id"],
            self.audit["subject_id"],
            "Test subject",
            [{"unit_number": "I", "unit_title": "Trees", "topics": [{"name": "Binary search trees"}]}],
        )
        with patch("backend.syllabus_matcher.semantic_similarities", return_value=([0.7, 0.1, 0.1], "test model")):
            first = run_coverage_analysis(self.audit["id"], covered_threshold=0.6, partial_threshold=0.3)
            cached = run_coverage_analysis(self.audit["id"], covered_threshold=0.6, partial_threshold=0.3)
            changed = run_coverage_analysis(self.audit["id"], covered_threshold=0.8, partial_threshold=0.3)
        self.assertFalse(first["cached"])
        self.assertTrue(cached["cached"])
        self.assertFalse(changed["cached"])
        self.assertEqual(len(db.list_coverage_results(self.audit["id"])), 1)

    def test_report_pdf_is_valid_and_full_workflow_persists_results(self):
        full = run_full_analysis(self.audit["id"])
        self.assertEqual(len(full["bloom"]["results"]), 3)
        self.assertEqual(len(full["difficulty"]["results"]), 3)
        self.assertIsNotNone(full["co_error"])
        data = {
            "audit": db.list_audits()[0],
            "questions": db.list_audit_questions(self.audit["id"]),
            "bloom": db.list_question_analyses(self.audit["id"], "bloom"),
            "difficulty": db.list_question_analyses(self.audit["id"], "difficulty"),
            "co_mappings": [
                {
                    "question_number": "Q1", "outcome_code": "CO1",
                    "confidence": 0.8, "verified": True,
                }
            ],
            "coverage": [],
            "coverage_percentage": None,
            "duplicate_groups": db.list_similarity_groups(self.audit["id"]),
            "analysis_runs": db.list_analysis_runs(self.audit["id"]),
        }
        pdf = generate_audit_pdf(data)
        self.assertTrue(pdf.startswith(b"%PDF-"))
        import pymupdf
        with pymupdf.open(stream=pdf, filetype="pdf") as document:
            text = "\n".join(page.get_text() for page in document)
            self.assertIn("AI-BASED QUESTION PAPER AUDIT", text)
            self.assertIn("Define a binary tree.", text)
            self.assertIn("OVERALL AUDIT SUMMARY", text)
        self.assertTrue(db.get_audit_results(self.audit["id"]))

    def test_report_html_escapes_uploaded_names(self):
        html = _report_cover_html(
            {"paper": '<img src=x onerror=alert(1)>', "subject": "<script>alert(2)</script>", "page_count": 1},
            1, 0, 0, None,
        )
        self.assertNotIn("<script>", html)
        self.assertNotIn("<img", html)
        self.assertIn("&lt;script&gt;", html)


if __name__ == "__main__":
    unittest.main()
