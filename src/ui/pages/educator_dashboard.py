import pandas as pd
import plotly.express as px
import streamlit as st
from src.database.connection import get_db
from src.database.models import Document, Examination, Question, Submission, Subject, Topic
from src.ui.components import metric_card, require_role


def render() -> None:
    user = require_role("educator")
    if not user:
        return

    st.title("Educator Dashboard")
    st.caption(f"Welcome back, {user['full_name']} — {user['institution']}")

    with get_db() as db:
        total_docs = db.query(Document).count()
        total_topics = db.query(Topic).count()
        total_questions = db.query(Question).filter(Question.is_practice.is_(False)).count()
        approved_questions = (
            db.query(Question)
            .filter(Question.status == "Approved", Question.is_practice.is_(False))
            .count()
        )
        total_exams = db.query(Examination).count()
        pending_submissions = (
            db.query(Submission).filter(Submission.status.in_(["Submitted", "Evaluated"])).count()
        )

        subjects = db.query(Subject).all()
        coverage_rows = []
        for subj in subjects:
            t_count = db.query(Topic).filter(Topic.subject_id == subj.id).count()
            covered_tids = {
                q.topic_id
                for q in db.query(Question)
                .filter(Question.subject_id == subj.id, Question.status == "Approved")
                .all()
                if q.topic_id
            }
            pct = round((len(covered_tids) / t_count) * 100, 1) if t_count else 0.0
            coverage_rows.append({"Subject": subj.name, "Total Topics": t_count, "Question Bank Coverage (%)": pct})

        recent_exams = db.query(Examination).order_by(Examination.created_at.desc()).limit(5).all()
        recent_rows = [
            {
                "Title": e.title,
                "Subject": e.subject.name if e.subject else "N/A",
                "Total Marks": e.total_marks,
                "Status": e.status,
                "Results Released": "Yes" if e.results_released else "No",
            }
            for e in recent_exams
        ]

    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        metric_card("Documents", total_docs, "Uploaded academic files")
    with c2:
        metric_card("Extracted Topics", total_topics, "Structured syllabus items")
    with c3:
        metric_card("Generated Questions", total_questions, "Total in bank")
    with c4:
        metric_card("Approved Questions", approved_questions, "Ready for exams")
    with c5:
        metric_card("Examinations", total_exams, f"{pending_submissions} pending reviews")

    col_left, col_right = st.columns(2)
    with col_left:
        st.subheader("Subject Question-Bank Syllabus Coverage")
        if coverage_rows:
            df_cov = pd.DataFrame(coverage_rows)
            fig = px.bar(
                df_cov,
                x="Subject",
                y="Question Bank Coverage (%)",
                text="Question Bank Coverage (%)",
                range_y=[0, 105],
                color_discrete_sequence=["#3730A3"],
            )
            fig.update_layout(height=320, margin=dict(l=10, r=10, t=20, b=10))
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Upload a document and extract topics to see subject coverage.")

    with col_right:
        st.subheader("Recent Examinations")
        if recent_rows:
            st.dataframe(pd.DataFrame(recent_rows), use_container_width=True, hide_index=True)
        else:
            st.info("No examinations created yet.")