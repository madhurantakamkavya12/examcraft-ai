from datetime import datetime
import streamlit as st
from src.database.connection import get_db
from src.database.models import Examination, Question, Subject, Topic
from src.services.exam_service import (
    analyze_syllabus_coverage,
    auto_select_balanced_questions,
    create_examination,
    evaluate_difficulty_balance,
)
from src.services.pdf_service import generate_exam_pdf
from src.ui.components import require_role


def render() -> None:
    user = require_role("educator")
    if not user:
        return

    st.title("Examination Creation & Paper Generator")
    st.caption("Assemble balanced examination papers manually or automatically, preview, export PDF, and publish.")

    with get_db() as db:
        subjects = db.query(Subject).order_by(Subject.name).all()
        subj_map = {s.name: s.id for s in subjects}

    if not subj_map:
        st.info("No subjects available yet.")
        return

    subj_name = st.selectbox("Subject", list(subj_map.keys()))
    subject_id = subj_map[subj_name]

    c1, c2, c3 = st.columns(3)
    exam_title = c1.text_input("Examination Title", value=f"{subj_name} Mid-Term Examination")
    institution = c2.text_input("Institution Name", value=user.get("institution", "ExamCraft Institute"))
    duration = c3.number_input("Duration (Minutes)", min_value=10, max_value=300, value=60)

    instructions = st.text_area(
        "Examination Instructions",
        value="Attempt all questions carefully. Read marks allocation before answering.",
        height=70,
    )

    st.subheader("Difficulty Distribution Target (%)")
    d1, d2, d3, d4 = st.columns(4)
    easy_pct = d1.number_input("Easy %", min_value=0, max_value=100, value=30)
    med_pct = d2.number_input("Medium %", min_value=0, max_value=100, value=40)
    hard_pct = d3.number_input("Hard %", min_value=0, max_value=100, value=30)
    target_marks = d4.number_input("Target Total Marks", min_value=5, max_value=300, value=20)

    if easy_pct + med_pct + hard_pct != 100:
        st.warning("Difficulty percentages should sum to 100%.")

    with get_db() as db:
        topics = db.query(Topic).filter(Topic.subject_id == subject_id).all()
        topic_map = {f"Unit {t.unit_number}: {t.topic_name}": t.id for t in topics}
        approved_pool = (
            db.query(Question)
            .filter(Question.subject_id == subject_id, Question.status == "Approved", Question.is_practice.is_(False))
            .all()
        )
        pool_items = [
            {
                "id": q.id,
                "topic_id": q.topic_id,
                "question_type": q.question_type,
                "difficulty": q.difficulty,
                "marks": q.marks,
                "label": f"#{q.id} [{q.question_type} | {q.difficulty} | {q.marks}M] {q.question_text[:70]}",
            }
            for q in approved_pool
        ]

    sel_topic_labels = st.multiselect("Filter Topics (optional — leave empty for all)", list(topic_map.keys()))
    sel_topic_ids = [topic_map[lbl] for lbl in sel_topic_labels]
    allowed_types = st.multiselect(
        "Question Types", ["MCQ", "Short Answer", "Long Answer", "Application"],
        default=["MCQ", "Short Answer", "Long Answer", "Application"],
    )

    mode = st.radio("Selection Mode", ["Auto-Generate Balanced Paper", "Manual Selection"], horizontal=True)

    if mode == "Auto-Generate Balanced Paper":
        if st.button("Auto-Assemble Question Paper", type="primary"):
            with get_db() as db:
                res = auto_select_balanced_questions(
                    db=db,
                    subject_id=subject_id,
                    total_marks=int(target_marks),
                    difficulty_target={"Easy": easy_pct, "Medium": med_pct, "Hard": hard_pct},
                    allowed_types=allowed_types,
                    topic_ids=sel_topic_ids or None,
                )
                st.session_state["draft_exam_q_ids"] = [q.id for q in res["selected_questions"]]
                for w in res["warnings"]:
                    st.warning(w)
                st.success(f"Selected {len(res['selected_questions'])} questions totaling {res['assigned_marks']} marks.")
    else:
        q_options = {
            item["label"]: item["id"]
            for item in pool_items
            if (not allowed_types or item["question_type"] in allowed_types)
            and (not sel_topic_ids or item["topic_id"] in sel_topic_ids)
        }
        chosen_labels = st.multiselect("Pick Approved Questions", list(q_options.keys()))
        st.session_state["draft_exam_q_ids"] = [q_options[l] for l in chosen_labels]

    draft_ids = st.session_state.get("draft_exam_q_ids", [])
    if draft_ids:
        with get_db() as db:
            chosen_qs = db.query(Question).filter(Question.id.in_(draft_ids)).all()
            selected_items = [{"question": q, "marks": q.marks} for q in chosen_qs]
            cov = analyze_syllabus_coverage(db, subject_id, selected_items)
            bal = evaluate_difficulty_balance(
                cov["actual_difficulty_pct"], {"Easy": easy_pct, "Medium": med_pct, "Hard": hard_pct}
            )

        st.divider()
        st.subheader("Pre-Publish Coverage & Difficulty Check")
        m1, m2, m3 = st.columns(3)
        m1.metric("Assigned Marks", cov["total_exam_marks"])
        m2.metric("Syllabus Coverage", f"{cov['overall_coverage_pct']}%")
        m3.metric("Difficulty Balance", "Balanced" if bal["is_balanced"] else "Imbalanced")

        for note in bal["notes"]:
            (st.success if bal["is_balanced"] else st.warning)(note)

        b_draft, b_pub = st.columns(2)
        publish_flag = None
        if b_draft.button("Save as Draft"):
            publish_flag = False
        if b_pub.button("Create & Publish Examination", type="primary"):
            publish_flag = True

        if publish_flag is not None:
            if not exam_title.strip():
                st.error("Examination title is required.")
            else:
                created_title = ""
                created_status = ""
                with get_db() as db:
                    chosen_qs = db.query(Question).filter(Question.id.in_(draft_ids)).all()
                    exam = create_examination(
                        db=db,
                        title=exam_title,
                        subject_id=subject_id,
                        created_by=user["id"],
                        institution_name=institution,
                        instructions=instructions,
                        duration_minutes=int(duration),
                        difficulty_target={"Easy": easy_pct, "Medium": med_pct, "Hard": hard_pct},
                        selected_questions=[{"question": q, "marks": q.marks} for q in chosen_qs],
                        publish_now=publish_flag,
                    )
                    created_title = exam.title
                    created_status = exam.status
                st.session_state["draft_exam_q_ids"] = []
                st.success(f"Examination '{created_title}' saved ({created_status}).")
                st.rerun()

    st.divider()
    st.subheader("Manage Existing Examinations & PDF Export")
    with get_db() as db:
        exams_db = db.query(Examination).order_by(Examination.created_at.desc()).all()
        exam_cards = [
            {
                "id": ex.id,
                "title": ex.title,
                "status": ex.status,
                "total_marks": ex.total_marks,
                "duration_minutes": ex.duration_minutes,
                "paper_pdf": generate_exam_pdf(ex, include_answer_key=False),
                "key_pdf": generate_exam_pdf(ex, include_answer_key=True),
            }
            for ex in exams_db
        ]

    for ex in exam_cards:
        with st.expander(f"{ex['title']} — {ex['status']} | {ex['total_marks']} Marks | {ex['duration_minutes']} Min"):
            p1, p2, p3 = st.columns(3)
            p1.download_button(
                "Download Question Paper (PDF)",
                data=ex["paper_pdf"],
                file_name=f"exam_{ex['id']}_paper.pdf",
                mime="application/pdf",
                key=f"pdf_q_{ex['id']}",
            )
            p2.download_button(
                "Download Paper + Answer Key (PDF)",
                data=ex["key_pdf"],
                file_name=f"exam_{ex['id']}_with_key.pdf",
                mime="application/pdf",
                key=f"pdf_k_{ex['id']}",
            )
            if ex["status"] == "Draft":
                if p3.button("Publish Exam", key=f"pub_{ex['id']}", type="primary"):
                    with get_db() as db:
                        row = db.query(Examination).filter(Examination.id == ex["id"]).first()
                        if row:
                            row.status = "Published"
                            row.published_at = datetime.utcnow()
                    st.success("Published for students.")
                    st.rerun()
            elif ex["status"] == "Published":
                if p3.button("Close Exam", key=f"cls_{ex['id']}"):
                    with get_db() as db:
                        row = db.query(Examination).filter(Examination.id == ex["id"]).first()
                        if row:
                            row.status = "Closed"
                    st.warning("Exam closed.")
                    st.rerun()