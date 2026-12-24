from __future__ import annotations

from dataclasses import dataclass

import pymupdf as fitz


MIN_TEXT_CHARACTERS = 80


class PDFProcessingError(ValueError):
    """Raised when an uploaded file cannot be read as a PDF."""


class PasswordProtectedPDFError(PDFProcessingError):
    """Raised when a PDF requires a password to open."""


@dataclass(frozen=True)
class ExtractedPDF:
    pages: list[dict[str, int | str | bool]]
    text: str
    page_count: int
    ocr_required: bool
    ocr_pages: list[int]


def extract_pdf_text(pdf_bytes: bytes) -> ExtractedPDF:
    """Extract page-level text and flag pages that likely need OCR."""
    if not pdf_bytes.startswith(b"%PDF-"):
        raise PDFProcessingError("The uploaded file does not have a valid PDF signature.")

    try:
        document = fitz.open(stream=pdf_bytes, filetype="pdf")
    except (fitz.FileDataError, ValueError) as error:
        raise PDFProcessingError("The PDF is damaged or could not be opened.") from error

    try:
        if document.needs_pass:
            raise PasswordProtectedPDFError("This PDF is password-protected. Upload an unlocked copy.")
        if document.page_count == 0:
            raise PDFProcessingError("The PDF contains no pages.")

        pages: list[dict[str, int | str | bool]] = []
        ocr_pages: list[int] = []
        for page_number, page in enumerate(document, start=1):
            page_text = page.get_text("text").strip()
            image_page = bool(page.get_images(full=True))
            needs_ocr = len("".join(page_text.split())) < MIN_TEXT_CHARACTERS and image_page
            if needs_ocr:
                ocr_pages.append(page_number)
            pages.append(
                {
                    "page_number": page_number,
                    "text": page_text,
                    "needs_ocr": needs_ocr,
                }
            )

        text = "\n\n".join(str(page["text"]) for page in pages if page["text"])
        if not text.strip() and not ocr_pages:
            ocr_pages = [int(page["page_number"]) for page in pages]
        return ExtractedPDF(
            pages=pages,
            text=text,
            page_count=document.page_count,
            ocr_required=bool(ocr_pages),
            ocr_pages=ocr_pages,
        )
    except fitz.FileDataError as error:
        raise PDFProcessingError("The PDF contains damaged or unreadable page data.") from error
    finally:
        document.close()
