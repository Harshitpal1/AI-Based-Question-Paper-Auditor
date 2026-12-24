import tempfile
import unittest
from pathlib import Path

import pymupdf as fitz

from database import db
from utils.document_workflow import process_uploaded_document


def _question_pdf() -> bytes:
    document = fitz.open()
    document.new_page().insert_text(
        (72, 72),
        "Q1. Explain a linked list. [5 marks]\nQ2. Compare arrays and lists.",
    )
    payload = document.tobytes()
    document.close()
    return payload


def _syllabus_pdf() -> bytes:
    document = fitz.open()
    document.new_page().insert_textbox(
        fitz.Rect(72, 72, 520, 720),
        "Subject: Data Structures\nUNIT I: Linear Structures\n- Arrays\n  - Traversal",
    )
    payload = document.tobytes()
    document.close()
    return payload


class DocumentWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temporary_directory.name) / "persistent.sqlite3"
        db.initialize_database(self.db_path)
        self.original_db_path = db.DB_PATH
        db.DB_PATH = self.db_path

    def tearDown(self):
        db.DB_PATH = self.original_db_path
        self.temporary_directory.cleanup()

    def test_question_upload_creates_history_and_reuses_duplicate(self):
        payload = _question_pdf()
        first = process_uploaded_document("midterm.pdf", payload, "question_paper", "Data Structures")
        second = process_uploaded_document("renamed-copy.pdf", payload, "question_paper", "Data Structures")

        self.assertFalse(first["duplicate"])
        self.assertEqual(len(first["questions"]), 2)
        self.assertTrue(second["duplicate"])
        self.assertEqual(len(db.list_audits()), 1)
        self.assertEqual(db.list_audits()[0]["question_count"], 2)

    def test_invalid_pdf_is_saved_as_failed_audit(self):
        result = process_uploaded_document("broken.pdf", b"not a pdf", "question_paper")
        self.assertEqual(result["document"]["status"], "failed")
        self.assertTrue(result["error"])
        self.assertEqual(db.list_audits()[0]["status"], "failed")

    def test_syllabus_upload_saves_structured_units_and_topics(self):
        result = process_uploaded_document("syllabus.pdf", _syllabus_pdf(), "syllabus")
        stored = db.get_syllabus(result["document"]["id"])

        self.assertEqual(stored["subject_name"], "Data Structures")
        self.assertEqual(stored["units"][0]["unit_title"], "Linear Structures")
        self.assertEqual(stored["units"][0]["topics"][0]["subtopics"][0]["topic_name"], "Traversal")


if __name__ == "__main__":
    unittest.main()
