import streamlit as st


def page_header(title: str, subtitle: str) -> None:
    st.markdown(
        f'<div class="page-header"><div class="eyebrow">QUESTION PAPER AUDITOR</div>'
        f'<h1>{title}</h1><p>{subtitle}</p></div>',
        unsafe_allow_html=True,
    )


def demo_notice() -> None:
    st.info("Demonstration workspace · Sample data only — no uploaded document has been analyzed.", icon="ℹ️")


def render_kpi(column, label: str, value: str, note: str, icon: str) -> None:
    column.markdown(
        f'<div class="kpi-card"><div class="kpi-top"><span>{label}</span>'
        f'<span class="kpi-icon">{icon}</span></div><div class="kpi-value">{value}</div>'
        f'<div class="kpi-note">{note}</div></div>',
        unsafe_allow_html=True,
    )
