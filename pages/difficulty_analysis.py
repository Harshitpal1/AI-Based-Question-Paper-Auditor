import pandas as pd
import plotly.express as px
import streamlit as st

from backend.analysis_service import run_difficulty_analysis, save_difficulty_correction
from utils.analysis_ui import audit_selector, gemini_checkbox, run_options
from database import db
from utils.ui import page_header


_LEVELS = ["Easy", "Medium", "Difficult"]


def render() -> None:
    page_header("Difficulty analysis", "Estimate task difficulty from reasoning demands and review each prediction.")
    audit = audit_selector("difficulty_audit")
    if not audit:
        return
    use_gemini = gemini_checkbox("difficulty_gemini")
    force = run_options("difficulty_force")
    if st.button("Analyze difficulty", type="primary"):
        try:
            with st.spinner("Assessing reasoning and problem-solving complexity…"):
                result = run_difficulty_analysis(audit["audit_id"], use_gemini=use_gemini, force=force)
            if result["warning"]:
                st.warning(f"Gemini failed; local analysis was used. {result['warning']}")
            elif result["cached"]:
                st.info("Showing saved predictions; no API call was made.")
            else:
                st.success("Difficulty predictions saved.")
        except ValueError as error:
            st.error(str(error))

    results = db.list_question_analyses(audit["audit_id"], "difficulty")
    if not results:
        st.info("Run analysis to classify the selected paper's extracted questions.")
        return

    counts = (
        pd.Series([item["predicted_label"] for item in results], dtype="string")
        .value_counts()
        .reindex(_LEVELS, fill_value=0)
        .rename_axis("Difficulty")
        .reset_index(name="Questions")
    )
    left, right = st.columns([1, 1.4], gap="large")
    with left:
        fig = px.bar(
            counts,
            x="Difficulty",
            y="Questions",
            color="Difficulty",
            category_orders={"Difficulty": _LEVELS},
            color_discrete_map={"Easy": "#a7c7f5", "Medium": "#547ee0", "Difficult": "#253f8e"},
        )
        fig.update_layout(height=310, showlegend=False, margin=dict(l=8, r=8, t=16, b=8), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig, width="stretch")
        st.dataframe(counts, hide_index=True, width="stretch")
    with right:
        frame = pd.DataFrame(
            [
                {
                    "_id": item["question_id"],
                    "Question ID": item["question_number"],
                    "Question": item["question_text"],
                    "Difficulty": item["predicted_label"],
                    "Confidence": item["confidence"],
                    "Verified": bool(item["verified"]),
                    "Rationale": item["rationale"],
                }
                for item in results
            ]
        )
        edited = st.data_editor(
            frame,
            key=f"difficulty_editor_{audit['audit_id']}",
            hide_index=True,
            width="stretch",
            disabled=["_id", "Question ID", "Question", "Confidence", "Rationale"],
            column_config={
                "_id": None,
                "Difficulty": st.column_config.SelectboxColumn(options=_LEVELS, required=True),
                "Confidence": st.column_config.NumberColumn(format="%.2f"),
                "Verified": st.column_config.CheckboxColumn(),
                "Rationale": st.column_config.TextColumn(width="large"),
            },
        )
        if st.button("Save difficulty corrections", key="save_difficulty"):
            try:
                original = {int(item["question_id"]): item for item in results}
                for row in edited.to_dict("records"):
                    question_id = int(row["_id"])
                    old = original[question_id]
                    label = str(row["Difficulty"])
                    verified = bool(row["Verified"])
                    if label != old["predicted_label"] or verified != bool(old["verified"]):
                        save_difficulty_correction(question_id, label, verified)
                st.success("Difficulty corrections saved.")
                st.rerun()
            except (ValueError, KeyError) as error:
                st.error(f"Could not save corrections: {error}")
    st.caption(
        "Local results combine semantic similarity to cognitive-demand descriptions with explicit task-structure "
        "and available mark evidence. Prototype scores are experimental, uncalibrated, and require review."
    )
