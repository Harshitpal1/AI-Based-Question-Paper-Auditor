import tempfile
import unittest
from pathlib import Path
import sqlite3

from database import db


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temporary_directory.name) / "auditor.sqlite3"
        db.initialize_database(self.db_path)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_initializes_relational_schema(self):
        with db._connect(self.db_path) as connection:
            tables = {
                row["name"]
                for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
            }
        self.assertTrue(
            {
                "subjects", "documents", "syllabus", "questions", "audit_records", "audit_results",
                "analysis_runs", "question_analyses", "question_co_mappings", "question_co_reviews",
                "coverage_results", "similar_question_groups",
            }.issubset(tables)
        )

    def test_foreign_keys_are_enforced(self):
        with db._connect(self.db_path) as connection:
            self.assertEqual(connection.execute("PRAGMA foreign_keys").fetchone()[0], 1)
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    """INSERT INTO questions
                       (document_id, question_number, question_text, position)
                       VALUES (9999, 'Q1', 'orphan', 1)"""
                )

    def test_saves_and_retrieves_questions_and_persistent_audit_history(self):
        subject = db.create_subject("Algorithms", self.db_path)
        document, created = db.create_document(
            subject_id=subject["id"],
            document_type="question_paper",
            filename="exam.pdf",
            sha256="digest-1",
            extracted_text="Q1. Explain the algorithm.",
            status="processed",
            db_path=self.db_path,
        )
        self.assertTrue(created)
        audit = db.create_audit_record(subject["id"], document["id"], "exam.pdf", "processed", self.db_path)
        db.save_questions(
            document["id"],
            [{"question_number": "Q1", "text": "Explain the algorithm.", "marks": 5, "position": 1}],
            self.db_path,
        )
        db.save_audit_result(audit["id"], "summary", {"question_count": 1}, self.db_path)

        self.assertEqual(db.list_questions(document["id"], self.db_path)[0]["question_text"], "Explain the algorithm.")
        self.assertEqual(db.get_audit_results(audit["id"], self.db_path)[0]["result"]["question_count"], 1)
        self.assertEqual(db.list_audits(self.db_path)[0]["question_count"], 1)
        question = db.list_questions(document["id"], self.db_path)[0]
        db.update_question(
            question["id"],
            "Q1(a)",
            "Explain the improved algorithm.",
            6,
            "Q1",
            self.db_path,
        )
        self.assertEqual(
            db.list_questions(document["id"], self.db_path)[0]["question_text"],
            "Explain the improved algorithm.",
        )
        self.assertEqual(
            db.list_questions(document["id"], self.db_path)[0]["parent_question_number"],
            "Q1",
        )

    def test_duplicate_document_is_not_inserted_twice(self):
        subject = db.create_subject("Algorithms", self.db_path)
        values = {
            "subject_id": subject["id"],
            "document_type": "syllabus",
            "filename": "syllabus.pdf",
            "sha256": "same-digest",
            "status": "processed",
            "db_path": self.db_path,
        }
        _, first_created = db.create_document(**values)
        duplicate, second_created = db.create_document(**values)
        self.assertTrue(first_created)
        self.assertFalse(second_created)
        self.assertEqual(duplicate["filename"], "syllabus.pdf")

    def test_syllabus_structure_round_trips(self):
        subject = db.create_subject("Operating Systems", self.db_path)
        document, _ = db.create_document(
            subject_id=subject["id"],
            document_type="syllabus",
            filename="os.pdf",
            sha256="digest-syllabus",
            status="processed",
            db_path=self.db_path,
        )
        db.save_syllabus(
            document["id"],
            subject["id"],
            "Operating Systems",
            [
                {
                    "unit_number": "I",
                    "unit_title": "Processes",
                    "topics": [{"name": "Scheduling", "subtopics": [{"name": "Round robin", "subtopics": []}]}],
                }
            ],
            self.db_path,
        )
        stored = db.get_syllabus(document["id"], self.db_path)
        self.assertEqual(stored["units"][0]["topics"][0]["subtopics"][0]["topic_name"], "Round robin")

    def test_reinitialization_preserves_existing_records(self):
        subject = db.create_subject("Networks", self.db_path)
        document, _ = db.create_document(
            subject_id=subject["id"], document_type="question_paper",
            filename="networks.pdf", sha256="keep-existing", status="processed",
            db_path=self.db_path,
        )
        audit = db.create_audit_record(subject["id"], document["id"], "networks.pdf", "processed", self.db_path)
        db.initialize_database(self.db_path)
        self.assertEqual(db.get_audit_by_document(document["id"], self.db_path)["id"], audit["id"])


if __name__ == "__main__":
    unittest.main()
