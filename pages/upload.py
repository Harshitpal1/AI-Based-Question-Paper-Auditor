import json
import sqlite3

import streamlit as st

from database import db
from utils.document_workflow import process_uploaded_document
from utils.ui import page_header


MAX_FILE_BYTES = 25 * 1024 * 1024


def _validate_files(files: list, document_type: str) -> tuple[list[dict], list[str]]:
    accepted = []
    errors = []
    for file in files:
        if not file.name.lower().endswith(".pdf"):
            errors.append(f"{file.name}: only PDF files are accepted.")
            continue
        if file.size > MAX_FILE_BYTES:
            errors.append(f"{file.name}: exceeds the 25 MB per-file limit.")
            continue
        if not file.getvalue().startswith(b"%PDF-"):
            errors.append(f"{file.name}: the file does not have a valid PDF signature.")
            continue
        accepted.append(
            {
                "Document": file.name,
                "Type": document_type,
                "Size": f"{file.size / 1024:.0f} KB",
                "file": file,
            }
        )
    return accepted, errors


def render() -> None:
    page_header("Document upload", "Upload question papers and syllabi to extract and save their contents.")

    paper_col, syllabus_col = st.columns(2, gap="large")
    with paper_col:
        st.markdown('<div class="upload-card"><div class="eyebrow">01 · ASSESSMENT</div><h3>Question papers</h3><p>Upload PDFs to extract, review, and save numbered questions.</p></div>', unsafe_allow_html=True)
        papers = st.file_uploader("Select question paper PDFs", type=["pdf"], accept_multiple_files=True, key="paper_upload")
    with syllabus_col:
        st.markdown('<div class="upload-card"><div class="eyebrow">02 · REFERENCE</div><h3>Course syllabi</h3><p>Extract subject, unit, topic, and subtopic structure from PDFs.</p></div>', unsafe_allow_html=True)
        syllabi = st.file_uploader("Select syllabus PDFs", type=["pdf"], accept_multiple_files=True, key="syllabus_upload")

    subject_name = st.text_input(
        "Subject name for question papers (optional)",
        help="If blank, the question-paper filename will be used. Syllabus subject names are read from the PDF when present.",
    )
    if st.button("Process and save PDFs", type="primary", disabled=not (papers or syllabi)):
        accepted_files = []
        errors: list[str] = []
        for files, label in ((papers or [], "Question paper"), (syllabi or [], "Syllabus")):
            valid, invalid = _validate_files(files, label)
            accepted_files.extend(valid)
            errors.extend(invalid)

        for error in errors:
            st.error(error)

        for item in accepted_files:
            doc_type = "question_paper" if item["Type"] == "Question paper" else "syllabus"
            try:
                with st.status(f"Processing {item['Document']}…", expanded=False) as processing:
                    result = process_uploaded_document(
                        item["Document"],
                        item["file"].getvalue(),
                        doc_type,
                        subject_name.strip() or None if doc_type == "question_paper" else None,
                    )
                    processing.update(
                        label=(
                            f"Processed {item['Document']}"
                            if not result.get("error")
                            else f"Could not process {item['Document']}"
                        ),
                        state="complete" if not result.get("error") else "error",
                    )
            except (sqlite3.Error, ValueError) as error:
                st.error(f"{item['Document']}: processing could not be saved: {error}")
                continue

            document = result["document"]
            if result.get("duplicate"):
                st.info(f"{item['Document']}: this PDF was already processed; showing the saved record.")
            if result.get("error"):
                st.error(f"{item['Document']}: {result['error']}")
            elif document["status"] == "ocr_required":
                ocr_pages = json.loads(document["ocr_pages_json"])
                st.warning(
                    f"{item['Document']}: text extraction is limited; OCR is required for page(s) "
                    f"{', '.join(map(str, ocr_pages))}."
                )
            elif result.get("duplicate"):
                continue
            elif doc_type == "question_paper":
                st.success(f"{item['Document']}: extracted and saved {len(result['questions'])} question(s).")
            else:
                unit_count = len((result.get("syllabus") or {}).get("units", []))
                st.success(f"{item['Document']}: extracted and saved {unit_count} syllabus unit(s).")

    st.markdown('<div class="section-heading">Workspace documents</div>', unsafe_allow_html=True)
    documents = db.list_documents()
    if documents:
        rows = [
            {
                "Document": document["filename"],
                "Type": "Question paper" if document["document_type"] == "question_paper" else "Syllabus",
                "Subject": document["subject_name"],
                "Pages": document["page_count"],
                "Status": document["status"].replace("_", " ").title(),
                "Uploaded": document["created_at"],
            }
            for document in documents
        ]
        st.dataframe(rows, hide_index=True, width="stretch")
        for document in documents:
            with st.expander(f"{document['filename']} · extracted text"):
                if document["error_message"]:
                    st.error(document["error_message"])
                if document["document_type"] == "syllabus":
                    syllabus = db.get_syllabus(document["id"])
                    if syllabus:
                        st.markdown(f"**Subject:** {syllabus['subject_name']}")
                        if syllabus["units"]:
                            syllabus_rows = []
                            for unit in syllabus["units"]:
                                for topic in unit["topics"]:
                                    subtopics = ", ".join(item["topic_name"] for item in topic["subtopics"])
                                    syllabus_rows.append(
                                        {
                                            "Unit": unit["unit_number"],
                                            "Unit title": unit["unit_title"],
                                            "Topic": topic["topic_name"],
                                            "Subtopics": subtopics,
                                        }
                                    )
                            if syllabus_rows:
                                st.dataframe(syllabus_rows, hide_index=True, width="stretch")
                            else:
                                st.info("Unit headings were extracted, but no topic list items were identified.")
                        else:
                            st.info("No explicit unit headings were identified in this syllabus.")
                if document["ocr_pages_json"] != "[]":
                    pages = ", ".join(map(str, json.loads(document["ocr_pages_json"])))
                    st.warning(f"OCR is required for page(s): {pages}. OCR is not performed in this phase.")
                page_texts = json.loads(document["page_texts_json"])
                if page_texts:
                    for page in page_texts:
                        st.markdown(f"**Page {page['page_number']}**")
                        st.text(page["text"] or "[No selectable text on this page]")
                elif document["extracted_text"]:
                    st.text(document["extracted_text"])
                else:
                    st.info("No text was extracted from this document.")
    else:
        st.info("No documents have been processed yet. Upload a PDF above to begin.")
