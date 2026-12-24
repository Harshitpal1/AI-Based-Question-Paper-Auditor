from pathlib import Path

import streamlit as st

from pages import (
    audit_report,
    blooms_taxonomy,
    co_mapping,
    dashboard,
    difficulty_analysis,
    history,
    question_extraction,
    repeated_questions,
    syllabus_coverage,
    upload,
)
from database.db import initialize_database
from utils.demo_data import initialize_session


ROOT = Path(__file__).parent

st.set_page_config(
    page_title="Question Paper Auditor",
    page_icon="📘",
    layout="wide",
    initial_sidebar_state="expanded",
)


def load_stylesheet() -> None:
    stylesheet = ROOT / "assets" / "style.css"
    st.markdown(f"<style>{stylesheet.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)


initialize_session()
initialize_database()
load_stylesheet()

with st.sidebar:
    st.markdown(
        """
        <div class="brand-lockup">
            <div class="brand-mark">QA</div>
            <div><div class="brand-name">QPaper Audit</div>
            <div class="brand-caption">ACADEMIC QUALITY SUITE</div></div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.caption("Workspace · Semester 5")

navigation = st.navigation(
    {
        "OVERVIEW": [
            st.Page(dashboard.render, title="Dashboard", url_path="dashboard", icon=":material/dashboard:", default=True),
        ],
        "AUDIT WORKSPACE": [
            st.Page(upload.render, title="Document upload", url_path="upload", icon=":material/upload_file:"),
            st.Page(question_extraction.render, title="Question extraction", url_path="questions", icon=":material/quiz:"),
            st.Page(blooms_taxonomy.render, title="Bloom's taxonomy", url_path="blooms-taxonomy", icon=":material/psychology:"),
            st.Page(co_mapping.render, title="Course outcomes", url_path="course-outcomes", icon=":material/account_tree:"),
            st.Page(syllabus_coverage.render, title="Syllabus coverage", url_path="syllabus-coverage", icon=":material/menu_book:"),
            st.Page(difficulty_analysis.render, title="Difficulty analysis", url_path="difficulty-analysis", icon=":material/insights:"),
            st.Page(repeated_questions.render, title="Repeated questions", url_path="repeated-questions", icon=":material/content_copy:"),
        ],
        "RECORDS": [
            st.Page(audit_report.render, title="Audit report", url_path="audit-report", icon=":material/description:"),
            st.Page(history.render, title="Audit history", url_path="audit-history", icon=":material/history:"),
        ],
    }
)

navigation.run()
