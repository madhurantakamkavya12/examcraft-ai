import pandas as pd
import plotly.express as px
import streamlit as st
from src.database.connection import get_db
from src.database.models import Examination
from src.services.exam_service import analyze_syllabus_coverage, evaluate_difficulty_balance
from src.ui.components import metric_card, require_role


def render() -> None:
    user = require_role("educator")
    if not user:
        return

    st.title("Smart Syllabus Coverage & Difficulty Analyzer")
    st.caption("Evaluate unit-wise coverage, underrepresented topics, and difficulty balance using real syllabus data.")

    with get_db() as db:
        exams = db.query(Examination).order_by(Examination.created_at.desc()).all()
        exam_map = {f"#{e.id} {e.title} ({e.subject.name if e.subject else ''})": e.id for e in exams}

    if not exam_map:
        st.info("Create an examination first to inspect its syllabus coverage.")
        return

    chosen = st.selectbox("Select Examination to Analyze", list(exam_map.keys()))
    exam_id = exam_map[chosen]

    with get_db() as db:
        exam = db.query(Examination).filter(Examination.id == exam_id).first()
        selected_items = [{"question": eq.question, "marks": eq.marks} for eq in exam.exam_questions]
        cov = analyze_syllabus_coverage(db, exam.subject_id, selected_items)
        target_diff = exam.difficulty_target or {"Easy": 30, "Medium": 40, "Hard": 30}
        bal = evaluate_difficulty_balance(cov["actual_difficulty_pct"], target_diff)
        q_count = len(selected_items)

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        metric_card("Total Syllabus Coverage", f"{cov['overall_coverage_pct']}%", f"{cov['covered_topics']}/{cov['total_topics']} topics")
    with c2:
        metric_card("Missing Topics", len(cov["missing_topics_data"]), "Uncovered in paper")
    with c3:
        metric_card("Exam Marks", cov["total_exam_marks"], f"{q_count} questions")
    with c4:
        metric_card("Difficulty Balance", "Balanced" if bal["is_balanced"] else "Needs Adjustment", bal["notes"][0])

    col_u, col_d = st.columns(2)
    with col_u:
        st.subheader("Unit-wise Syllabus Coverage")
        if cov["unit_breakdown"]:
            df_u = pd.DataFrame(cov["unit_breakdown"])
            fig_u = px.bar(
                df_u,
                x="unit_label",
                y="coverage_pct",
                text="coverage_pct",
                range_y=[0, 105],
                labels={"unit_label": "Unit", "coverage_pct": "Coverage %"},
                color_discrete_sequence=["#0F294A"],
            )
            st.plotly_chart(fig_u, use_container_width=True)
            st.dataframe(
                df_u[["unit_label", "covered_topics", "total_topics", "coverage_pct", "marks"]],
                use_container_width=True,
                hide_index=True,
            )

    with col_d:
        st.subheader("Target vs Actual Difficulty (%)")
        diff_rows = [
            {
                "Difficulty": lvl,
                "Target (%)": float(target_diff.get(lvl, 0)),
                "Actual (%)": cov["actual_difficulty_pct"][lvl],
            }
            for lvl in ("Easy", "Medium", "Hard")
        ]
        df_d = pd.DataFrame(diff_rows)
        fig_d = px.bar(
            df_d.melt(id_vars="Difficulty", var_name="Type", value_name="Percentage"),
            x="Difficulty",
            y="Percentage",
            color="Type",
            barmode="group",
            color_discrete_sequence=["#94A3B8", "#3730A3"],
        )
        st.plotly_chart(fig_d, use_container_width=True)
        for note in bal["notes"]:
            (st.success if bal["is_balanced"] else st.warning)(note)

    st.divider()
    st.subheader("Missing Topics & Recommended Improvements")
    if cov["missing_topics_data"]:
        for mt in cov["missing_topics_data"]:
            st.warning(f"Missing: **Unit {mt['unit_number']} ({mt['unit_title']}) — {mt['topic_name']}**")
        if cov["recommended_questions_data"]:
            st.info(f"Found {len(cov['recommended_questions_data'])} approved question(s) in the Question Bank covering missing topics:")
            for rq in cov["recommended_questions_data"][:6]:
                st.write(f"- **#{rq['id']}** [{rq['difficulty']}, {rq['marks']}M]: {rq['question_text']}")
        else:
            st.info("Generate new questions for the missing topics in AI Question Generation.")
    else:
        st.success("100% of extracted syllabus topics are represented in this examination!")