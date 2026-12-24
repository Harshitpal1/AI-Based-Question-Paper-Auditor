import pandas as pd
import plotly.express as px
import streamlit as st

from backend.syllabus_matcher import coverage_percentage
from database import db
from utils.analysis_ui import audit_selector
from utils.ui import page_header, render_kpi


_BLOOM_LEVELS = ["Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create"]


def render() -> None:
    page_header("Audit overview", "A live view of persisted paper records and completed analyses.")
    audit = audit_selector("dashboard_audit")
    if not audit:
        st.info("Upload and process a question paper to start an audit. No sample metrics are displayed here.")
        return

    questions = db.list_audit_questions(audit["audit_id"])
    bloom = db.list_question_analyses(audit["audit_id"], "bloom")
    difficulty = db.list_question_analyses(audit["audit_id"], "difficulty")
    coverage = db.list_coverage_results(audit["audit_id"])
    audits = db.list_audits()

    average_difficulty = None
    if difficulty:
        values = {"Easy": 1, "Medium": 2, "Difficult": 3}
        numeric = [values[item["predicted_label"]] for item in difficulty if item["predicted_label"] in values]
        average_difficulty = sum(numeric) / len(numeric) if numeric else None
    coverage_value = coverage_percentage(coverage)

    first, second, third, fourth = st.columns(4)
    analyzed_papers = sum(item["status"] == "processed" and item["question_count"] > 0 for item in audits)
    render_kpi(first, "Papers analyzed", str(analyzed_papers), "Processed question-paper audits", "📄")
    render_kpi(second, "Questions extracted", str(len(questions)), audit["paper"], "▤")
    render_kpi(
        third,
        "Average difficulty",
        f"{average_difficulty:.1f} / 3" if average_difficulty is not None else "Not analyzed",
        f"{len(difficulty)} saved predictions",
        "◐",
    )
    render_kpi(
        fourth,
        "Syllabus coverage",
        f"{coverage_value:.1f}%" if coverage_value is not None else "Not analyzed",
        f"{len(coverage)} topics scored",
        "◎",
    )

    left, right = st.columns([1.2, 1], gap="large")
    with left:
        st.markdown('<div class="section-heading">Bloom distribution</div>', unsafe_allow_html=True)
        if bloom:
            distribution = (
                pd.Series([item["predicted_label"] for item in bloom], dtype="string")
                .value_counts()
                .reindex(_BLOOM_LEVELS, fill_value=0)
                .rename_axis("Level")
                .reset_index(name="Questions")
            )
            fig = px.bar(
                distribution,
                x="Level",
                y="Questions",
                color="Level",
                color_discrete_sequence=["#bed3f5", "#9ebcf0", "#789ce7", "#557de0", "#355ecb", "#2146a8"],
            )
            fig.update_layout(height=310, showlegend=False, margin=dict(l=8, r=8, t=16, b=8), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
            fig.update_yaxes(gridcolor="#edf1f7", rangemode="tozero")
            st.plotly_chart(fig, width="stretch")
        else:
            st.info("Bloom classification has not been run for this audit.")
    with right:
        st.markdown('<div class="section-heading">Analysis status</div>', unsafe_allow_html=True)
        available_outcomes = db.list_course_outcomes(audit["subject_id"])
        st.dataframe(
            [
                {"Module": "Bloom classification", "Status": f"{len(bloom)}/{len(questions)} questions analyzed"},
                {"Module": "Course outcome mapping", "Status": f"{len(db.list_question_co_mappings(audit['audit_id']))} mappings" if available_outcomes else "Official CO descriptions required"},
                {"Module": "Syllabus coverage", "Status": f"{len(coverage)} topics analyzed" if coverage else "Not analyzed"},
                {"Module": "Difficulty analysis", "Status": f"{len(difficulty)}/{len(questions)} questions analyzed"},
                {"Module": "Repeated questions", "Status": f"{len(db.list_similarity_groups(audit['audit_id']))} reviewed candidate groups"},
            ],
            hide_index=True,
            width="stretch",
        )

    st.markdown('<div class="section-heading">Recent saved audits</div>', unsafe_allow_html=True)
    st.dataframe(
        [
            {
                "Paper": item["paper"],
                "Subject": item["subject"],
                "Questions": item["question_count"],
                "Status": item["status"].replace("_", " ").title(),
                "Created": item["created_at"],
            }
            for item in audits[:5]
        ],
        hide_index=True,
        width="stretch",
    )
