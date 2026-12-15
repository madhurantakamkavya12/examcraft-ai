import streamlit as st
from src.database.connection import get_db
from src.database.models import Examination, Submission
from src.services.evaluation_service import (
    release_exam_results,
    run_ai_evaluation_for_submission,
    update_educator_review,
)
from src.services.vector_service import VectorService
from src.ui.components import require_role


def render() -> None:
    user = require_role("educator")
    if not user:
        return

    st.title("AI-Assisted Answer Evaluation & Grading Review")
    st.caption("AI-generated marks are suggestions only. Review, adjust marks/feedback, and approve before releasing results.")

    vector_svc = VectorService()

    with get_db() as db:
        exams = db.query(Examination).order_by(Examination.created_at.desc()).all()
        exam_map = {f"#{e.id} {e.title} ({'Released' if e.results_released else e.status})": e.id for e in exams}

    if not exam_map:
        st.info("No examinations available.")
        return

    chosen_exam = st.selectbox("Select Examination", list(exam_map.keys()))
    exam_id = exam_map[chosen_exam]

    with get_db() as db:
        subs = (
            db.query(Submission)
            .filter(Submission.examination_id == exam_id, Submission.status != "In Progress")
            .all()
        )
        sub_list = [
            {
                "id": s.id,
                "label": f"{s.student.full_name} ({s.student.email}) — {s.status} | {s.total_score}/{s.max_score}",
            }
            for s in subs
        ]

    if not sub_list:
        st.info("No student submissions yet for this examination.")
        return

    top_a, top_b = st.columns(2)
    if top_a.button("Run AI Evaluation for All Submissions", type="primary"):
        total_eval = 0
        all_errs = []
        with st.spinner("Evaluating descriptive answers via Gemini..."):
            with get_db() as db:
                subs_db = (
                    db.query(Submission)
                    .filter(Submission.examination_id == exam_id, Submission.status != "In Progress")
                    .all()
                )
                for s in subs_db:
                    cnt, errs = run_ai_evaluation_for_submission(db, s)
                    total_eval += cnt
                    all_errs.extend(errs)
        for er in all_errs:
            st.error(er)
        st.success(f"Evaluated {total_eval} descriptive answer(s). Review suggested marks below.")
        st.rerun()

    if top_b.button("Approve & Release All Results to Students"):
        with get_db() as db:
            ex_db = db.query(Examination).filter(Examination.id == exam_id).first()
            rel_cnt = release_exam_results(db, ex_db, vector_svc)
        st.success(f"Released results for {rel_cnt} student submission(s) and updated performance analytics.")
        st.rerun()

    sub_map = {s["label"]: s["id"] for s in sub_list}
    chosen_sub = st.selectbox("Select Student Submission", list(sub_map.keys()))
    sub_id = sub_map[chosen_sub]

    with get_db() as db:
        sub = db.query(Submission).filter(Submission.id == sub_id).first()
        sub_data = {
            "student_name": sub.student.full_name,
            "total_score": sub.total_score,
            "max_score": sub.max_score,
            "percentage": sub.percentage,
            "answers": [
                {
                    "q_text": ans.question.question_text,
                    "q_type": ans.question.question_type,
                    "q_marks": ans.question.marks,
                    "ref_answer": ans.question.reference_answer,
                    "rubric": ans.question.marking_rubric,
                    "selected_option_id": ans.selected_option_id,
                    "answer_text": ans.answer_text or "",
                    "ev": (
                        {
                            "id": ans.evaluation.id,
                            "ai_suggested_marks": ans.evaluation.ai_suggested_marks,
                            "final_marks": ans.evaluation.final_marks,
                            "max_marks": ans.evaluation.max_marks,
                            "ai_feedback": ans.evaluation.ai_feedback or "",
                            "educator_feedback": ans.evaluation.educator_feedback or "",
                            "missing_concepts": ans.evaluation.missing_concepts or [],
                            "incorrect_points": ans.evaluation.incorrect_points or [],
                        }
                        if ans.evaluation
                        else None
                    ),
                }
                for ans in sub.answers
            ],
        }

    st.subheader(
        f"Submission Review — {sub_data['student_name']} ({sub_data['total_score']}/{sub_data['max_score']} | {sub_data['percentage']}%)"
    )

    for a in sub_data["answers"]:
        ev = a["ev"]
        with st.expander(
            f"Q: {a['q_text'][:80]}... [{a['q_type']} | "
            f"Marks: {ev['final_marks'] if ev else 0}/{ev['max_marks'] if ev else a['q_marks']}]"
        ):
            st.write("**Reference Answer:**", a["ref_answer"])
            if a["rubric"]:
                st.caption(f"Rubric: {a['rubric']}")
            if a["q_type"] == "MCQ":
                st.write(f"**Selected Option ID:** {a['selected_option_id']}")
            else:
                st.info(f"**Student Answer:**\n\n{a['answer_text'] or '(No answer provided)'}")

            if ev:
                st.write(f"**AI Suggested Marks:** {ev['ai_suggested_marks']} / {ev['max_marks']}")
                st.write("**AI Feedback:**", ev["ai_feedback"])
                if ev["missing_concepts"]:
                    st.warning("Missing Concepts: " + ", ".join(ev["missing_concepts"]))
                if ev["incorrect_points"]:
                    st.error("Incorrect Points: " + ", ".join(ev["incorrect_points"]))

                new_marks = st.number_input(
                    "Educator Final Marks",
                    min_value=0.0,
                    max_value=float(ev["max_marks"]),
                    value=float(ev["final_marks"]),
                    step=0.5,
                    key=f"ev_m_{ev['id']}",
                )
                new_fb = st.text_area(
                    "Educator Feedback (Optional override / addition)",
                    value=ev["educator_feedback"] or ev["ai_feedback"],
                    key=f"ev_fb_{ev['id']}",
                )
                if st.button("Save Review", key=f"ev_save_{ev['id']}", type="primary"):
                    with get_db() as db:
                        update_educator_review(db, ev["id"], user["id"], new_marks, new_fb)
                    st.success("Evaluation updated.")
                    st.rerun()
            else:
                st.warning("Not evaluated yet. Click 'Run AI Evaluation' above.")