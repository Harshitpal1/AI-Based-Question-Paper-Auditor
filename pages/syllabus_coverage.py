import json

import plotly.express as px
import streamlit as st

from backend.analysis_service import run_coverage_analysis
from backend.syllabus_matcher import DEFAULT_COVERED_THRESHOLD, DEFAULT_PARTIAL_THRESHOLD
from database import db
from utils.analysis_ui import audit_selector, run_options
from utils.ui import page_header


def render() -> None:
    page_header("Syllabus coverage", "Match extracted questions to topics from the selected subject's actual syllabus.")
    audit = audit_selector("coverage_audit")
    if not audit:
        return
    syllabi = db.list_subject_syllabi(audit["subject_id"])
    if not syllabi:
        st.info("No syllabus is available for this subject. Upload the official syllabus from Document upload.")
        return

    syllabus_by_id = {int(item["document_id"]): item for item in syllabi}
    syllabus_id = st.selectbox(
        "Syllabus reference",
        list(syllabus_by_id),
        format_func=lambda value: f"{syllabus_by_id[value]['filename']} · {syllabus_by_id[value]['subject_name']}",
    )
    covered_threshold = st.slider("Covered similarity threshold", 0.30, 0.90, DEFAULT_COVERED_THRESHOLD, 0.05)
    partial_threshold = st.slider("Partial similarity threshold", 0.10, covered_threshold, min(DEFAULT_PARTIAL_THRESHOLD, covered_threshold), 0.05)
    force = run_options("coverage_force")
    if st.button("Analyze syllabus coverage", type="primary"):
        try:
            with st.spinner("Matching questions with syllabus topics…"):
                result = run_coverage_analysis(
                    audit["audit_id"],
                    syllabus_document_id=syllabus_id,
                    covered_threshold=covered_threshold,
                    partial_threshold=partial_threshold,
                    force=force,
                )
            st.success("Coverage results saved." if not result["cached"] else "Showing saved coverage results.")
        except ValueError as error:
            st.error(str(error))

    results = db.list_coverage_results(audit["audit_id"])
    if not results:
        st.info("Run coverage analysis to compare this paper with the selected syllabus.")
        return

    weighted_coverage = (
        100
        * sum({"Covered": 1.0, "Partial": 0.5, "Uncovered": 0.0}.get(item["coverage_status"], 0) for item in results)
        / len(results)
    )
    st.metric("Explainable coverage score", f"{weighted_coverage:.1f}%", "Covered = 1, Partial = 0.5, Uncovered = 0")
    st.caption(
        "Formula: 100 × (Covered topics + 0.5 × Partial topics) ÷ all extracted topics. "
        "This measures topic presence, not syllabus weighting or depth."
    )

    data = [
        {
            "Unit": item["unit_number"],
            "Unit title": item["unit_title"],
            "Topic": item["topic_name"],
            "Status": item["coverage_status"],
            "Confidence / similarity": item["confidence"],
        }
        for item in results
    ]
    left, right = st.columns([1.2, 1], gap="large")
    with left:
        fig = px.bar(
            data,
            x="Topic",
            y="Confidence / similarity",
            color="Status",
            color_discrete_map={"Covered": "#4169d8", "Partial": "#e6ae49", "Uncovered": "#d9e1ef"},
            hover_data=["Unit", "Unit title"],
        )
        fig.update_layout(height=330, margin=dict(l=8, r=8, t=12, b=70), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", xaxis_title=None, yaxis_title="Best cosine similarity")
        fig.update_xaxes(tickangle=-35)
        fig.update_yaxes(range=[0, 1], gridcolor="#edf1f7")
        st.plotly_chart(fig, width="stretch")
    with right:
        st.dataframe(data, hide_index=True, width="stretch")

    st.markdown('<div class="section-heading">Related question evidence</div>', unsafe_allow_html=True)
    question_lookup = {
        int(item["id"]): item
        for item in db.list_audit_questions(audit["audit_id"])
    }
    for item in results:
        related_ids = json.loads(item["related_question_ids_json"])
        label = f"Unit {item['unit_number']} · {item['topic_name']} · {item['coverage_status']}"
        with st.expander(label):
            st.write(item["rationale"])
            if related_ids:
                for question_id in related_ids:
                    question = question_lookup.get(int(question_id))
                    if question:
                        st.markdown(
                            f"- **{question['question_number']}** ({question['paper']}): "
                            f"{question['question_text']}"
                        )
            else:
                st.caption("No question exceeded the partial-coverage threshold.")
    st.caption(f"Thresholds used: Covered ≥ {covered_threshold:.2f}; Partial ≥ {partial_threshold:.2f}.")
