import pandas as pd
import plotly.express as px
import streamlit as st

from backend.analysis_service import run_bloom_analysis, save_bloom_correction
from backend.bloom_classifier import BLOOM_LEVELS
from database import db
from utils.analysis_ui import audit_selector, gemini_checkbox, run_options
from utils.ui import page_header


def render() -> None:
    page_header("Bloom's taxonomy", "Classify each extracted question and review the reasoning and confidence.")
    audit = audit_selector("bloom_audit")
    if not audit:
        return
    use_gemini = gemini_checkbox("bloom_gemini")
    force = run_options("bloom_force")
    if st.button("Classify questions", type="primary"):
        try:
            with st.spinner("Classifying questions…"):
                result = run_bloom_analysis(audit["audit_id"], use_gemini=use_gemini, force=force)
            if result["warning"]:
                st.warning(f"Gemini was unavailable; local analysis was used. {result['warning']}")
            elif result["cached"]:
                st.info("Showing saved predictions; no API call was made.")
            else:
                st.success("Bloom classification saved.")
        except (ValueError, RuntimeError) as error:
            st.error(str(error))

    results = db.list_question_analyses(audit["audit_id"], "bloom")
    if not results:
        st.info("Run classification to generate predictions from this paper's extracted questions.")
        return

    distribution = pd.Series(
        [item["predicted_label"] for item in results],
        dtype="string",
    ).value_counts().reindex(BLOOM_LEVELS, fill_value=0).rename_axis("Bloom level").reset_index(name="Questions")
    chart, table = st.columns([1.1, 1], gap="large")
    with chart:
        fig = px.bar(
            distribution,
            x="Bloom level",
            y="Questions",
            color="Bloom level",
            color_discrete_sequence=["#bed3f5", "#9ebcf0", "#789ce7", "#557de0", "#355ecb", "#2146a8"],
        )
        fig.update_layout(height=320, showlegend=False, margin=dict(l=8, r=8, t=16, b=8), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig, width="stretch")
    with table:
        st.dataframe(distribution, hide_index=True, width="stretch")
        st.caption("Local prototype similarity and Gemini confidence are uncalibrated estimates; verify predictions before relying on them.")

    frame = pd.DataFrame(
        [
            {
                "Question ID": item["question_number"],
                "Question text": item["question_text"],
                "Predicted Bloom level": item["predicted_label"],
                "Confidence": item["confidence"],
                "Verified": bool(item["verified"]),
                "Rationale": item["rationale"],
                "_id": item["question_id"],
            }
            for item in results
        ]
    )
    edited = st.data_editor(
        frame,
        key=f"bloom_editor_{audit['audit_id']}",
        hide_index=True,
        width="stretch",
        disabled=["Question ID", "Question text", "Confidence", "Rationale", "_id"],
        column_config={
            "_id": None,
            "Predicted Bloom level": st.column_config.SelectboxColumn(options=BLOOM_LEVELS, required=True),
            "Confidence": st.column_config.NumberColumn(format="%.2f"),
            "Verified": st.column_config.CheckboxColumn(
                help="Mark corrected or reviewed classifications as verified to protect them from later re-runs."
            ),
            "Rationale": st.column_config.TextColumn(width="large"),
        },
    )
    if st.button("Save Bloom corrections", key="save_bloom_corrections"):
        try:
            old = {int(item["question_id"]): item for item in results}
            for row in edited.to_dict("records"):
                question_id = int(row["_id"])
                previous = old[question_id]
                label = str(row["Predicted Bloom level"])
                verified = bool(row["Verified"])
                if label != previous["predicted_label"] or verified != bool(previous["verified"]):
                    if label != previous["predicted_label"] or verified:
                        save_bloom_correction(question_id, label, verified)
            st.success("Corrections saved.")
            st.rerun()
        except (ValueError, KeyError) as error:
            st.error(f"Could not save Bloom corrections: {error}")
