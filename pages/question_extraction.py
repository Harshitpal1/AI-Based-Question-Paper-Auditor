import json
import sqlite3

import pandas as pd
import streamlit as st

from database import db
from utils.ui import page_header


def render() -> None:
    page_header("Question extraction", "Review extracted question text and correct numbering, wording, or marks.")
    documents = [
        document
        for document in db.list_documents()
        if document["document_type"] == "question_paper"
    ]
    if not documents:
        st.info("No question papers are stored yet. Upload a PDF from Document upload to extract questions.")
        return

    labels = {
        document["id"]: f"{document['filename']} · {document['subject_name']} · {document['status'].replace('_', ' ').title()}"
        for document in documents
    }
    document_id = st.selectbox(
        "Question paper",
        options=list(labels),
        format_func=lambda value: labels[value],
    )
    document = db.get_document(document_id)
    if not document:
        st.error("The selected document could not be loaded from the database.")
        return

    if document["status"] == "ocr_required":
        pages = ", ".join(map(str, json.loads(document["ocr_pages_json"])))
        st.warning(f"Scanned or image-only content detected on page(s) {pages}. OCR is required and is not included in this phase.")
    elif document["status"] == "needs_review":
        st.warning("No numbered questions were detected automatically. Verify the extracted text and numbering format.")
    elif document["status"] == "failed":
        st.error(document["error_message"] or "This document could not be processed.")

    questions = db.list_questions(document_id)
    if questions:
        frame = pd.DataFrame(
            [
                {
                    "ID": question["id"],
                    "Question number": question["question_number"],
                    "Parent": question["parent_question_number"] or "",
                    "Question text": question["question_text"],
                    "Marks": question["marks"],
                }
                for question in questions
            ]
        )
        st.caption(f"{len(frame)} extracted question(s) · edits are saved to this local database.")
        edited = st.data_editor(
            frame,
            key=f"question_editor_{document_id}",
            hide_index=True,
            width="stretch",
            disabled=["ID"],
            column_config={
                "ID": None,
                "Question number": st.column_config.TextColumn(required=True),
                "Parent": st.column_config.TextColumn(),
                "Question text": st.column_config.TextColumn(required=True, width="large"),
                "Marks": st.column_config.NumberColumn(min_value=0, step=1),
            },
        )
        if st.button("Save question edits", type="primary"):
            original = {question["id"]: question for question in questions}
            try:
                for row in edited.to_dict("records"):
                    question_id = int(row["ID"])
                    old = original[question_id]
                    marks_value = row["Marks"]
                    marks = None if pd.isna(marks_value) else int(marks_value)
                    if (
                        str(row["Question number"]).strip() != old["question_number"]
                        or str(row["Parent"]).strip() != (old["parent_question_number"] or "")
                        or str(row["Question text"]).strip() != old["question_text"]
                        or marks != old["marks"]
                    ):
                        db.update_question(
                            question_id,
                            str(row["Question number"]),
                            str(row["Question text"]),
                            marks,
                            str(row["Parent"]) if str(row["Parent"]).strip() else None,
                        )
                st.success("Question edits saved.")
                st.rerun()
            except (sqlite3.Error, ValueError, KeyError) as error:
                st.error(f"Could not save question edits: {error}")
    else:
        st.info("There are no structured questions to edit for this document.")

    with st.expander("Verify extracted PDF text", expanded=not bool(questions)):
        if document["error_message"]:
            st.error(document["error_message"])
        pages = json.loads(document["page_texts_json"])
        if pages:
            for page in pages:
                st.markdown(f"**Page {page['page_number']}**")
                st.text(page["text"] or "[No selectable text on this page]")
        elif document["extracted_text"]:
            st.text(document["extracted_text"])
        else:
            st.info("No text is available for this document.")
