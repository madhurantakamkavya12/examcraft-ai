import pandas as pd
import plotly.express as px
import streamlit as st
from src.database.connection import get_db
from src.database.models import Submission
from src.services.analytics_service import get_student_performance_summary
from src.ui.components import metric_card, require_role


def render() -> None:
    user = require_role("student")
    if not user:
        return

    st.title("Performance Analytics")
    st.caption("Comprehensive topic-wise, unit-wise, and difficulty-wise assessment insights.")

    with get_db() as db:
        summary = get_student_performance_summary(db, user["id"])
        released_subs = (
            db.query(Submission)
            .filter(Submission.student_id == user["id"], Submission.status == "Released")
            .all()
        )
        feedback_cards = [
            {
                "title": s.examination.title if s.examination else "Exam",
                "total_score": s.total_score,
                "max_score": s.max_score,
                "percentage": s.percentage,
                "answers": [
                    {
                        "q_text": ans.question.question_text,
                        "final_marks": ans.evaluation.final_marks if ans.evaluation else None,
                        "max_marks": ans.evaluation.max_marks if ans.evaluation else None,
                        "feedback": (ans.evaluation.educator_feedback or ans.evaluation.ai_feedback) if ans.evaluation else "",
                        "missing_concepts": ans.evaluation.missing_concepts if ans.evaluation else [],
                    }
                    for ans in s.answers
                ],
            }
            for s in released_subs
        ]

    c1, c2, c3 = st.columns(3)
    with c1:
        metric_card("Released Assessments", summary["completed_exams"])
    with c2:
        metric_card("Overall Average", f"{summary['average_percentage']}%")
    with c3:
        metric_card("Latest Trend", f"{summary['improvement_delta']:+}%", "Compared to previous exam")

    if not summary["history"]:
        st.info("No released results yet. Analytics will populate once your educator releases exam results.")
        return

    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Score Trend Over Time")
        df_h = pd.DataFrame(summary["history"])
        fig_h = px.line(df_h, x="exam_title", y="percentage", markers=True, range_y=[0, 105])
        st.plotly_chart(fig_h, use_container_width=True)

    with col2:
        st.subheader("Difficulty-wise Performance")
        if summary["difficulty_scores"]:
            df_d = pd.DataFrame(summary["difficulty_scores"])
            fig_d = px.bar(
                df_d, x="difficulty", y="percentage", text="percentage", range_y=[0, 105],
                color_discrete_sequence=["#3730A3"],
            )
            st.plotly_chart(fig_d, use_container_width=True)

    col3, col4 = st.columns(2)
    with col3:
        st.subheader("Topic-wise Accuracy (%)")
        if summary["topic_scores"]:
            df_t = pd.DataFrame(summary["topic_scores"])
            fig_t = px.bar(
                df_t, x="topic_name", y="percentage", text="percentage", range_y=[0, 105],
                color_discrete_sequence=["#0F294A"],
            )
            st.plotly_chart(fig_t, use_container_width=True)

    with col4:
        st.subheader("Unit-wise Accuracy (%)")
        if summary["unit_scores"]:
            df_u = pd.DataFrame(summary["unit_scores"])
            st.dataframe(df_u, use_container_width=True, hide_index=True)

    st.divider()
    st.subheader("Detailed Feedback from Released Examinations")
    for s in feedback_cards:
        with st.expander(f"{s['title']} — {s['total_score']}/{s['max_score']} ({s['percentage']}%)"):
            for ans in s["answers"]:
                st.markdown(f"**Q:** {ans['q_text']}")
                if ans["final_marks"] is not None:
                    st.write(f"Marks: **{ans['final_marks']}/{ans['max_marks']}**")
                    st.write("Feedback:", ans["feedback"])
                    if ans["missing_concepts"]:
                        st.caption("Missing concepts: " + ", ".join(ans["missing_concepts"]))
                st.divider()