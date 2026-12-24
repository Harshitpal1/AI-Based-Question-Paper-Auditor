import unittest

import pymupdf as fitz

from backend.question_processor import extract_questions
from backend.pdf_extractor import (
    PDFProcessingError,
    PasswordProtectedPDFError,
    extract_pdf_text,
)


def _make_pdf(text: str = "", *, password: str | None = None) -> bytes:
    document = fitz.open()
    page = document.new_page()
    if text:
        page.insert_text((72, 72), text)
    options = {}
    if password:
        options = {
            "encryption": fitz.PDF_ENCRYPT_AES_256,
            "owner_pw": "owner-password",
            "user_pw": password,
        }
    data = document.tobytes(**options)
    document.close()
    return data


class PDFExtractorTests(unittest.TestCase):
    def test_extracts_text_page_by_page(self):
        source = fitz.open()
        source.new_page().insert_text((72, 72), "First page has selectable text for this audit.")
        source.new_page().insert_text((72, 72), "Second page has more selectable text.")
        pdf_bytes = source.tobytes()
        source.close()

        result = extract_pdf_text(pdf_bytes)

        self.assertEqual(result.page_count, 2)
        self.assertEqual([page["page_number"] for page in result.pages], [1, 2])
        self.assertIn("First page", result.pages[0]["text"])
        self.assertIn("Second page", result.text)
        self.assertFalse(result.ocr_required)

    def test_extracts_table_like_question_rows_and_marks(self):
        document = fitz.open()
        page = document.new_page()
        page.draw_rect(fitz.Rect(65, 55, 540, 105))
        page.draw_line(fitz.Point(65, 80), fitz.Point(540, 80))
        page.insert_textbox(
            fitz.Rect(75, 58, 530, 78),
            "1. Explain linked lists. [4 marks]",
        )
        page.insert_textbox(
            fitz.Rect(75, 83, 530, 103),
            "2. Compare arrays and lists. [6 marks]",
        )
        payload = document.tobytes()
        document.close()
        extracted = extract_pdf_text(payload)
        questions = extract_questions(extracted.text)
        self.assertEqual([question["question_number"] for question in questions], ["1", "2"])
        self.assertEqual([question["marks"] for question in questions], [4, 6])

    def test_flags_textless_pdf_for_ocr(self):
        result = extract_pdf_text(_make_pdf())
        self.assertTrue(result.ocr_required)
        self.assertEqual(result.ocr_pages, [1])

    def test_scanned_image_page_is_flagged_for_ocr(self):
        document = fitz.open()
        page = document.new_page()
        pixmap = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 24, 24), 0)
        pixmap.clear_with(255)
        page.insert_image(fitz.Rect(72, 72, 120, 120), pixmap=pixmap)
        payload = document.tobytes()
        document.close()
        result = extract_pdf_text(payload)
        self.assertTrue(result.ocr_required)
        self.assertEqual(result.ocr_pages, [1])

    def test_reports_password_protected_pdf(self):
        with self.assertRaises(PasswordProtectedPDFError):
            extract_pdf_text(_make_pdf("Protected content", password="secret"))

    def test_rejects_invalid_pdf(self):
        with self.assertRaises(PDFProcessingError):
            extract_pdf_text(b"not a PDF")

    def test_rejects_empty_file_with_actionable_message(self):
        with self.assertRaisesRegex(PDFProcessingError, "valid PDF signature"):
            extract_pdf_text(b"")

    def test_rejects_corrupted_pdf_payload(self):
        with self.assertRaises(PDFProcessingError):
            extract_pdf_text(b"%PDF-1.7\nthis is not a valid PDF document")


if __name__ == "__main__":
    unittest.main()
