from __future__ import annotations

import hashlib
from pathlib import Path

from backend.pdf_extractor import PDFProcessingError, extract_pdf_text
from backend.question_processor import extract_questions
from backend.syllabus_processor import extract_syllabus
from database import db


def process_uploaded_document(
    filename: str,
    pdf_bytes: bytes,
    document_type: str,
    subject_name: str | None = None,
) -> dict:
    """Extract, classify by document kind, and persist one uploaded PDF."""
    digest = hashlib.sha256(pdf_bytes).hexdigest()
    existing = db.get_document_by_hash(document_type, digest)
    if existing:
        return _existing_document(existing)

    fallback_subject = subject_name or Path(filename).stem
    try:
        extracted = extract_pdf_text(pdf_bytes)
    except PDFProcessingError as error:
        subject = db.create_subject(fallback_subject)
        document, created = db.create_document(
            subject_id=subject["id"],
            document_type=document_type,
            filename=filename,
            sha256=digest,
            status="failed",
            error_message=str(error),
        )
        result = {"document": document, "duplicate": not created, "error": str(error)}
        if created and document_type == "question_paper":
            result["audit"] = db.create_audit_record(
                subject["id"],
                document["id"],
                filename,
                "failed",
            )
        return result

    questions: list[dict] = []
    syllabus_data: dict | None = None
    if document_type == "question_paper":
        questions = extract_questions(extracted.text)
        effective_subject = subject_name or Path(filename).stem
    elif document_type == "syllabus":
        syllabus_data = extract_syllabus(extracted.text, fallback_subject)
        effective_subject = syllabus_data["subject_name"]
    else:
        raise ValueError("document_type must be 'question_paper' or 'syllabus'.")

    subject = db.create_subject(effective_subject)
    status = "ocr_required" if extracted.ocr_required else "processed"
    if document_type == "question_paper" and not questions and not extracted.ocr_required:
        status = "needs_review"
    document, created = db.create_document(
        subject_id=subject["id"],
        document_type=document_type,
        filename=filename,
        sha256=digest,
        page_count=extracted.page_count,
        extracted_text=extracted.text,
        page_texts=extracted.pages,
        ocr_pages=extracted.ocr_pages,
        status=status,
    )
    if not created:
        return _existing_document(document)

    result = {
        "document": document,
        "duplicate": False,
        "extracted": extracted,
        "questions": questions,
        "syllabus": syllabus_data,
        "error": None,
    }

    if document_type == "question_paper":
        audit = db.create_audit_record(
            subject["id"],
            document["id"],
            filename,
            status,
        )
        db.save_questions(document["id"], questions)
        result["audit"] = audit
    elif syllabus_data is not None:
        db.save_syllabus(
            document["id"],
            subject["id"],
            syllabus_data["subject_name"],
            syllabus_data["units"],
        )
        for outcome in syllabus_data.get("course_outcomes", []):
            db.save_course_outcome(
                subject["id"],
                outcome["code"],
                outcome["description"],
                document["id"],
            )
    return result


def _existing_document(document: dict) -> dict:
    result = {
        "document": document,
        "duplicate": True,
        "error": document.get("error_message"),
    }
    if document["document_type"] == "question_paper":
        result["questions"] = db.list_questions(document["id"])
        result["audit"] = db.get_audit_by_document(document["id"])
    else:
        result["syllabus"] = db.get_syllabus(document["id"])
    return result
