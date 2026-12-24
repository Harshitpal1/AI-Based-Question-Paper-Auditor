import streamlit as st

from backend.analysis_service import run_duplicate_analysis
from database import db
from utils.analysis_ui import audit_selector, run_options
from utils.ui import page_header


def render() -> None:
    page_header("Repeated questions", "Find exact repeats and semantic candidates across papers in this subject.")
    audit = audit_selector("repeated_audit")
    if not audit:
        return
    threshold = st.slider("Semantic similarity threshold", 0.50, 0.98, 0.78, 0.02)
    force = run_options("repeated_force")
    if st.button("Detect repeated questions", type="primary"):
        try:
            with st.spinner("Comparing questions within this subject…"):
                result = run_duplicate_analysis(audit["audit_id"], threshold=threshold, force=force)
            st.success("Comparison groups saved." if not result["cached"] else "Showing saved groups.")
        except ValueError as error:
            st.error(str(error))

    groups = db.list_similarity_groups(audit["audit_id"])
    if not groups:
        st.info("Run detection to compare normalized exact text and semantic similarities.")
        return

    st.caption(
        f"{len(groups)} candidate group(s) · threshold {threshold:.0%}. "
        "Semantic candidates are suggestions, not automatically accepted duplicates."
    )
    for group in groups:
        members = group["members"]
        label = f"{group['match_type']} · {len(members)} questions · threshold {group['threshold']:.0%}"
        with st.expander(label):
            st.warning("Review the question text and source paper before treating this group as a repeated question.")
            for member in members:
                st.markdown(
                    f"**{member['paper']} · {member['question_number']}** "
                    f"({member['similarity']:.0%} similarity)\n\n{member['question_text']}"
                )
                st.divider()
            confirmed = st.checkbox(
                "I reviewed and confirm these questions are repeated",
                value=bool(group["confirmed"]),
                key=f"confirm_repeat_{group['id']}",
            )
            if st.button("Save review status", key=f"save_repeat_{group['id']}"):
                db.set_similarity_group_confirmed(group["id"], confirmed)
                st.success("Review status saved.")
    st.caption(
        "Exact matching is whitespace/punctuation/case normalized. Semantic matching uses the configured "
        "Sentence Transformer when available; otherwise the displayed source model is a TF-IDF lexical baseline."
    )
