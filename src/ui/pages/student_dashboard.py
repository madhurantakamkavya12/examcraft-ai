import pandas as pd
import streamlit as st
from src.database.connection import get_db
from src.database.models import Examination, LearningRecommendation, Submission
from src.services.analytics_service import get_student_performance_summary
from src.ui.components import metric_card, require_role


def render() -> None:
    user = require_role("student")
    if not user:
        return

    st.title("Student Dashboard")
    st.caption(f"Welcome, {user['full_name']} — Track exams, grades, and adaptive revision targets.")

    with get_db() as db:
        published_exams = db.query(Examination).filter(Examination.status == "Published").all()
        my_subs = {
            s.examination_id: s
            for s in db.query(Submission).filter(Submission.student_id == user["id"]).all()
        }
        available_count = sum(
            1 for e in published_exams if e.id not in my_subs or my_subs[e.id].status == "In Progress"
        )
        summary = get_student_performance_summary(db, user["id"])
        active_recs = (
            db.query(LearningRecommendation)
            .filter(
                LearningRecommendation.student_id == user["id"],
                LearningRecommendation.status == "Active",
            )
            .all()
        )
        rec_rows = [
            {
                "Topic": r.topic.topic_name if r.topic else "General",
                "Recommended Difficulty": r.recommended_difficulty,
                "Guidance": r.reason,
            }
            for r in active_recs
        ]

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        metric_card("Available Exams", available_count, "Ready to attempt")
    with c2:
        metric_card("Completed Exams", summary["completed_exams"], "Results released")
    with c3:
        metric_card("Average Score", f"{summary['average_percentage']}%", f"Delta: {summary['improvement_delta']:+}%")
    with c4:
        metric_card("Revision Targets", len(rec_rows), "Weak topics identified")

    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Recent Released Results")
        if summary["history"]:
            st.dataframe(pd.DataFrame(summary["history"][-5:]), use_container_width=True, hide_index=True)
        else:
            st.info("No released examination results yet.")

    with col2:
        st.subheader("Strong & Weak Topics")
        if summary["strong_topics"]:
            st.success("Strong: " + ", ".join(t["topic_name"] for t in summary["strong_topics"][:4]))
        if summary["weak_topics"]:
            st.warning("Needs Revision: " + ", ".join(t["topic_name"] for t in summary["weak_topics"][:4]))
        if not summary["strong_topics"] and not summary["weak_topics"]:
            st.info("Complete an exam to view topic strengths and weaknesses.")

    st.subheader("Recommended Revision Topics")
    if rec_rows:
        st.dataframe(pd.DataFrame(rec_rows), use_container_width=True, hide_index=True)
    else:
        st.info("No active revision warnings.")