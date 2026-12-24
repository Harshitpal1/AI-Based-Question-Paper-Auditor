from __future__ import annotations

import streamlit as st

from backend.ai_provider import gemini_available
from database import db


def audit_selector(key: str = "selected_audit") -> dict | None:
    audits = db.list_audits()
    if not audits:
        st.info("No question-paper audits are stored yet. Upload and process a PDF first.")
        return None
    by_id = {int(audit["audit_id"]): audit for audit in audits}
    selected_id = st.selectbox(
        "Question-paper audit",
        list(by_id),
        format_func=lambda value: (
            f"{by_id[value]['paper']} · {by_id[value]['subject']} · {by_id[value]['created_at']}"
        ),
        key=key,
    )
    return by_id[selected_id]


def gemini_checkbox(key: str) -> bool:
    available = gemini_available()
    if not available:
        st.caption("Gemini is not configured. Local analysis will be used.")
    return st.checkbox(
        "Use Gemini for contextual analysis (sends question text to Google)",
        value=False,
        disabled=not available,
        key=key,
    )


def run_options(key: str) -> bool:
    return st.checkbox("Re-run non-manually-verified predictions", value=False, key=key)
