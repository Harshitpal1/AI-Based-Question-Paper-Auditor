import streamlit as st

from database import db
from utils.ui import page_header


def render() -> None:
    page_header("Audit history", "Browse question-paper processing records saved in the local SQLite database.")
    records = db.list_audits()
    if not records:
        st.info("No audit records are saved yet. Process a question-paper PDF from Document upload.")
        return

    frame_rows = [
        {
            "Paper": record["paper"],
            "Subject": record["subject"],
            "Questions": record["question_count"],
            "Pages": record["page_count"],
            "Status": record["status"].replace("_", " ").title(),
            "Date": record["created_at"],
        }
        for record in records
    ]
    statuses = ["All", *sorted({row["Status"] for row in frame_rows})]
    status_filter = st.selectbox("Filter by status", statuses)
    visible_rows = frame_rows if status_filter == "All" else [
        row for row in frame_rows if row["Status"] == status_filter
    ]
    st.dataframe(visible_rows, hide_index=True, width="stretch")

    st.markdown('<div class="section-heading">Audit details</div>', unsafe_allow_html=True)
    if visible_rows:
        visible_ids = [
            record["audit_id"]
            for record in records
            if any(row["Paper"] == record["paper"] and row["Subject"] == record["subject"] for row in visible_rows)
        ]
        record_by_id = {record["audit_id"]: record for record in records}
        selected_id = st.selectbox(
            "Select a saved audit",
            visible_ids,
            format_func=lambda value: (
                f"{record_by_id[value]['paper']} · {record_by_id[value]['subject']} · "
                f"{record_by_id[value]['created_at']}"
            ),
        )
        selected = record_by_id[selected_id]
        st.write(
            f"**{selected['subject']}** · {selected['question_count']} question(s) · "
            f"{selected['page_count']} PDF page(s)"
        )
        st.caption(f"Document status: {selected['document_status'].replace('_', ' ').title()}")
        questions = db.list_questions(selected["document_id"])
        if questions:
            st.dataframe(
                [
                    {
                        "Number": question["question_number"],
                        "Question": question["question_text"],
                        "Marks": question["marks"],
                    }
                    for question in questions
                ],
                hide_index=True,
                width="stretch",
            )
