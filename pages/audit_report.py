from html import escape

import streamlit as st

from backend.analysis_service import run_full_analysis
from backend.audit_report import build_audit_report_data
from backend.report_generator import generate_audit_pdf
from utils.analysis_ui import audit_selector, gemini_checkbox, run_options
from utils.ui import page_header


def _report_cover_html(audit: dict, question_count: int, bloom_count: int, co_count: int, coverage_value: float | None) -> str:
    safe_paper = escape(str(audit["paper"]))
    safe_subject = escape(str(audit["subject"]))
    coverage_text = "Not analyzed" if coverage_value is None else f"{coverage_value:.1f}% syllabus coverage"
    return (
        f'<div class="report-cover"><div class="eyebrow">QUESTION PAPER AUDIT</div>'
        f'<h2>{safe_paper}</h2><p>{safe_subject} · {audit["page_count"]} PDF pages</p>'
        f'<div class="report-meta">{question_count} extracted questions&nbsp;&nbsp; · &nbsp;&nbsp;'
        f'{bloom_count} Bloom predictions&nbsp;&nbsp; · &nbsp;&nbsp;'
        f'{co_count} CO mappings&nbsp;&nbsp; · &nbsp;&nbsp;{coverage_text}</div></div>'
    )


def render() -> None:
    page_header("Audit report", "Run available analyses and download a report based on this audit's saved results.")
    audit = audit_selector("report_audit")
    if not audit:
        return
    use_gemini = gemini_checkbox("report_gemini")
    force = run_options("report_force")
    if st.button("Run complete audit analysis", type="primary"):
        try:
            with st.spinner("Running available question-paper analyses…"):
                result = run_full_analysis(audit["audit_id"], use_gemini=use_gemini, force=force)
            st.success("Available analyses completed and saved.")
            if result["co_error"]:
                st.warning(result["co_error"])
            if result["coverage_error"]:
                st.warning(result["coverage_error"])
            for name in ("bloom", "difficulty"):
                warning = result[name].get("warning")
                if warning:
                    st.warning(f"{name.title()} fell back to local analysis: {warning}")
        except (ValueError, RuntimeError) as error:
            st.error(f"Analysis could not be completed: {error}")

    try:
        data = build_audit_report_data(audit["audit_id"])
    except ValueError as error:
        st.error(str(error))
        return

    question_count = len(data["questions"])
    bloom_count = len(data["bloom"])
    difficulty_count = len(data["difficulty"])
    co_count = len(data["co_mappings"])
    coverage_value = data["coverage_percentage"]
    st.markdown(
        _report_cover_html(audit, question_count, bloom_count, co_count, coverage_value),
        unsafe_allow_html=True,
    )
    st.info("Report sections without saved results are explicitly marked as not analyzed or unavailable.")

    with st.expander("Report contents", expanded=True):
        st.write(f"**Document:** {audit['paper']} · {audit['subject']} · {audit['page_count']} pages")
        st.write(f"**Questions:** {question_count}")
        st.write(f"**Bloom:** {bloom_count}/{question_count} classifications stored")
        st.write(
            "**Course Outcomes:** "
            f"{co_count} mappings stored" if co_count else "**Course Outcomes:** no supplied COs or mappings"
        )
        st.write(
            "**Syllabus coverage:** "
            f"{coverage_value:.1f}%" if coverage_value is not None else "**Syllabus coverage:** not analyzed"
        )
        st.write(f"**Difficulty:** {difficulty_count}/{question_count} predictions stored")
        st.write(f"**Repeated-question groups:** {len(data['duplicate_groups'])} candidate groups")
        st.write(f"**Analysis runs recorded:** {len(data['analysis_runs'])}")
        if data["coverage"]:
            uncovered = [item["topic_name"] for item in data["coverage"] if item["coverage_status"] == "Uncovered"]
            st.write(f"**Uncovered topics:** {', '.join(uncovered) if uncovered else 'None identified'}")

    try:
        pdf = generate_audit_pdf(data)
    except (ValueError, RuntimeError) as error:
        st.error(f"Could not generate the report PDF: {error}")
        return
    safe_name = "".join(char if char.isalnum() or char in "-_" else "_" for char in audit["paper"])
    st.download_button(
        "Download audit report (PDF)",
        data=pdf,
        file_name=f"{safe_name or 'audit'}-audit-report.pdf",
        mime="application/pdf",
        type="primary",
    )
