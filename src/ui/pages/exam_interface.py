from datetime import datetime, timedelta
import streamlit as st
from src.database.connection import get_db
from src.database.models import Examination, StudentAnswer, Submission
from src.services.evaluation_service import grade_mcqs_for_submission
from src.ui.components import require_role


def _finalize_submission(db, sub: Submission) -> None:
    now = datetime.utcnow()
    sub.submitted_at = now
    sub.time_taken_seconds = max(0, int((now - sub.started_at).total_seconds()))
    sub.status = "Submitted"
    grade_mcqs_for_submission(db, sub)
    db.flush()


def _upsert_answer(db, sub_id: int, question_id: int, selected_opt_id, ans_text: str) -> None:
    existing = (
        db.query(StudentAnswer)
        .filter(StudentAnswer.submission_id == sub_id, StudentAnswer.question_id == question_id)
        .first()
    )
    if existing:
        existing.selected_option_id = selected_opt_id
        existing.answer_text = ans_text
        existing.saved_at = datetime.utcnow()
    else:
        db.add(
            StudentAnswer(
                submission_id=sub_id,
                question_id=question_id,
                selected_option_id=selected_opt_id,
                answer_text=ans_text,
            )
        )


def render() -> None:
    user = require_role("student")
    if not user:
        return

    st.title("Online Examination Portal")
    active_exam_id = st.session_state.get("active_exam_id")

    if not active_exam_id:
        with get_db() as db:
            published = (
                db.query(Examination)
                .filter(Examination.status == "Published")
                .order_by(Examination.published_at.desc())
                .all()
            )
            subs = {
                s.examination_id: {
                    "status": s.status,
                    "total_score": s.total_score,
                    "max_score": s.max_score,
                    "percentage": s.percentage,
                }
                for s in db.query(Submission).filter(Submission.student_id == user["id"]).all()
            }
            exam_cards = [
                {
                    "id": ex.id,
                    "title": ex.title,
                    "subject_name": ex.subject.name if ex.subject else "N/A",
                    "total_marks": ex.total_marks,
                    "duration_minutes": ex.duration_minutes,
                    "instructions": ex.instructions,
                    "results_released": ex.results_released,
                    "sub": subs.get(ex.id),
                }
                for ex in published
            ]

        if not exam_cards:
            st.info("No published examinations are currently available.")
            return

        for ex in exam_cards:
            sub = ex["sub"]
            with st.container(border=True):
                st.subheader(ex["title"])
                st.write(
                    f"**Subject:** {ex['subject_name']} | "
                    f"**Total Marks:** {ex['total_marks']} | **Duration:** {ex['duration_minutes']} mins"
                )
                st.caption(ex["instructions"])
                if sub and sub["status"] in ("Submitted", "Evaluated", "Released"):
                    if ex["results_released"] or sub["status"] == "Released":
                        st.success(f"Completed — Score: {sub['total_score']}/{sub['max_score']} ({sub['percentage']}%)")
                    else:
                        st.info("Submitted — Awaiting educator evaluation and result release.")
                else:
                    btn_label = "Resume Examination" if sub else "Start Examination"
                    if st.button(btn_label, key=f"start_ex_{ex['id']}", type="primary"):
                        with get_db() as db:
                            existing = (
                                db.query(Submission)
                                .filter(
                                    Submission.examination_id == ex["id"],
                                    Submission.student_id == user["id"],
                                )
                                .first()
                            )
                            if not existing:
                                db.add(
                                    Submission(
                                        examination_id=ex["id"],
                                        student_id=user["id"],
                                        started_at=datetime.utcnow(),
                                        max_score=float(ex["total_marks"]),
                                        status="In Progress",
                                    )
                                )
                        st.session_state["active_exam_id"] = ex["id"]
                        st.session_state["exam_q_idx"] = 0
                        st.rerun()
        return

    # ---------- Active Examination Attempt ----------
    expired = False
    invalid_state = False
    exam_data = None
    with get_db() as db:
        exam = db.query(Examination).filter(Examination.id == active_exam_id).first()
        sub = (
            db.query(Submission)
            .filter(Submission.examination_id == active_exam_id, Submission.student_id == user["id"])
            .first()
        )
        if not exam or not sub or sub.status != "In Progress":
            invalid_state = True
        else:
            deadline = sub.started_at + timedelta(minutes=exam.duration_minutes)
            remaining = int((deadline - datetime.utcnow()).total_seconds())
            if remaining <= 0:
                _finalize_submission(db, sub)
                expired = True
            else:
                ordered_eqs = sorted(exam.exam_questions, key=lambda x: x.question_order)
                ans_map = {
                    a.question_id: {
                        "selected_option_id": a.selected_option_id,
                        "answer_text": a.answer_text or "",
                    }
                    for a in sub.answers
                }
                exam_data = {
                    "sub_id": sub.id,
                    "title": exam.title,
                    "total_marks": exam.total_marks,
                    "remaining": remaining,
                    "questions": [
                        {
                            "question_id": eq.question.id,
                            "section_name": eq.section_name,
                            "marks": eq.marks,
                            "question_text": eq.question.question_text,
                            "question_type": eq.question.question_type,
                            "options": [
                                {"id": o.id, "label": o.option_label, "text": o.option_text}
                                for o in sorted(eq.question.options, key=lambda x: x.option_label)
                            ],
                        }
                        for eq in ordered_eqs
                    ],
                    "ans_map": ans_map,
                }

    if invalid_state:
        st.session_state["active_exam_id"] = None
        st.rerun()
        return

    if expired:
        st.session_state["active_exam_id"] = None
        st.warning("Time expired! Your saved answers were automatically submitted.")
        st.rerun()
        return

    mins, secs = divmod(exam_data["remaining"], 60)
    h1, h2 = st.columns([4, 1.5])
    h1.subheader(f"{exam_data['title']} ({exam_data['total_marks']} Marks)")
    h2.error(f"⏱️ Remaining: {mins:02d}:{secs:02d}")

    questions = exam_data["questions"]
    if not questions:
        st.error("This examination has no questions.")
        return

    q_idx = min(st.session_state.get("exam_q_idx", 0), len(questions) - 1)
    nav_cols = st.columns(min(len(questions), 10))
    for i, q_item in enumerate(questions):
        a = exam_data["ans_map"].get(q_item["question_id"])
        answered = bool(a and (a["selected_option_id"] is not None or a["answer_text"].strip()))
        if nav_cols[i % len(nav_cols)].button(f"{'✓' if answered else ''}Q{i+1}", key=f"qnav_{i}"):
            st.session_state["exam_q_idx"] = i
            st.rerun()

    cur_q = questions[q_idx]
    qid = cur_q["question_id"]
    existing_ans = exam_data["ans_map"].get(qid)

    with st.container(border=True):
        st.markdown(f"**{cur_q['section_name']} | Question {q_idx + 1} of {len(questions)}** ({cur_q['marks']} Marks)")
        st.write(cur_q["question_text"])

        selected_opt_id = None
        ans_text = ""
        if cur_q["question_type"] == "MCQ":
            opts = cur_q["options"]
            opt_labels = [f"({o['label']}) {o['text']}" for o in opts]
            opt_ids = [o["id"] for o in opts]
            default_idx = (
                opt_ids.index(existing_ans["selected_option_id"])
                if existing_ans and existing_ans["selected_option_id"] in opt_ids
                else None
            )
            choice = st.radio("Select Answer", opt_labels, index=default_idx, key=f"mcq_{qid}")
            if choice is not None:
                selected_opt_id = opt_ids[opt_labels.index(choice)]
        else:
            ans_text = st.text_area(
                "Your Answer",
                value=existing_ans["answer_text"] if existing_ans else "",
                height=180,
                key=f"txt_{qid}",
            )

        c_save, c_prev, c_next = st.columns(3)
        save_clicked = c_save.button("Save Answer", type="primary")
        prev_clicked = c_prev.button("← Previous", disabled=q_idx == 0)
        next_clicked = c_next.button("Next →", disabled=q_idx >= len(questions) - 1)

        if save_clicked or prev_clicked or next_clicked:
            with get_db() as db:
                _upsert_answer(db, exam_data["sub_id"], qid, selected_opt_id, ans_text)
            if save_clicked:
                st.success("Answer saved.")
                st.rerun()
            elif prev_clicked:
                st.session_state["exam_q_idx"] = q_idx - 1
                st.rerun()
            elif next_clicked:
                st.session_state["exam_q_idx"] = q_idx + 1
                st.rerun()

    st.divider()
    confirm = st.checkbox("I confirm I want to finalize and submit my examination.")
    if st.button("Final Submit Examination", type="primary", disabled=not confirm):
        with get_db() as db:
            _upsert_answer(db, exam_data["sub_id"], qid, selected_opt_id, ans_text)
            sub = db.query(Submission).filter(Submission.id == exam_data["sub_id"]).first()
            if sub and sub.status == "In Progress":
                _finalize_submission(db, sub)
        st.session_state["active_exam_id"] = None
        st.success("Examination submitted successfully!")
        st.rerun()