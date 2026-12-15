import streamlit as st
from src.database.connection import get_db
from src.database.models import Question, Subject
from src.ui.components import require_role, status_badge, verification_badge


def render() -> None:
    user = require_role("educator")
    if not user:
        return

    st.title("Question Bank Management")
    st.caption("Search, filter, inspect source evidence, edit, and approve questions.")

    with get_db() as db:
        subjects = db.query(Subject).order_by(Subject.name).all()
        subj_opts = {"All Subjects": None, **{s.name: s.id for s in subjects}}

    f1, f2, f3, f4, f5 = st.columns(5)
    sel_subj = f1.selectbox("Subject", list(subj_opts.keys()))
    sel_type = f2.selectbox("Type", ["All", "MCQ", "Short Answer", "Long Answer", "Application"])
    sel_diff = f3.selectbox("Difficulty", ["All", "Easy", "Medium", "Hard"])
    sel_status = f4.selectbox("Approval Status", ["All", "Approved", "Pending", "Rejected"])
    search_kw = f5.text_input("Search Keyword")

    with get_db() as db:
        q_query = db.query(Question).filter(Question.is_practice.is_(False))
        if subj_opts[sel_subj] is not None:
            q_query = q_query.filter(Question.subject_id == subj_opts[sel_subj])
        if sel_type != "All":
            q_query = q_query.filter(Question.question_type == sel_type)
        if sel_diff != "All":
            q_query = q_query.filter(Question.difficulty == sel_diff)
        if sel_status != "All":
            q_query = q_query.filter(Question.status == sel_status)
        if search_kw.strip():
            q_query = q_query.filter(Question.question_text.ilike(f"%{search_kw.strip()}%"))

        questions_db = q_query.order_by(Question.created_at.desc()).all()
        questions = [
            {
                "id": q.id,
                "question_text": q.question_text,
                "question_type": q.question_type,
                "difficulty": q.difficulty,
                "bloom_level": q.bloom_level,
                "marks": q.marks,
                "reference_answer": q.reference_answer,
                "explanation": q.explanation or "",
                "status": q.status,
                "verification_status": q.verification_status,
                "verification_notes": q.verification_notes or "",
                "similarity_score": q.similarity_score or 0.0,
                "similar_question_id": q.similar_question_id,
                "topic_label": f"Unit {q.topic.unit_number}: {q.topic.topic_name}" if q.topic else "Unmapped",
                "options": [
                    {"label": o.option_label, "text": o.option_text, "is_correct": o.is_correct}
                    for o in sorted(q.options, key=lambda x: x.option_label)
                ],
                "sources": [
                    {"score": s.retrieval_score or 0.0, "passage": s.source_passage}
                    for s in q.sources
                ],
            }
            for q in questions_db
        ]

    st.write(f"Showing **{len(questions)}** question(s).")

    for q in questions:
        qid = q["id"]
        with st.expander(
            f"#{qid} [{q['status']}] ({q['question_type']} | {q['difficulty']} | {q['marks']}M) — {q['question_text'][:85]}"
        ):
            st.markdown(
                verification_badge(q["verification_status"])
                + status_badge(f"Bloom: {q['bloom_level']}", "indigo")
                + status_badge(q["topic_label"], "indigo"),
                unsafe_allow_html=True,
            )
            if q["similarity_score"] >= 0.78:
                st.warning(f"Similarity Flag: {q['similarity_score']:.2f} (Matched Question #{q['similar_question_id']})")

            new_text = st.text_area("Question Text", value=q["question_text"], key=f"qb_txt_{qid}")
            new_ans = st.text_area("Reference Answer / Key", value=q["reference_answer"], key=f"qb_ans_{qid}")
            new_exp = st.text_area("Explanation", value=q["explanation"], key=f"qb_exp_{qid}")

            c1, c2, c3, c4 = st.columns(4)
            new_diff = c1.selectbox(
                "Difficulty", ["Easy", "Medium", "Hard"],
                index=["Easy", "Medium", "Hard"].index(q["difficulty"]), key=f"qb_d_{qid}"
            )
            blooms = ["Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create"]
            new_bloom = c2.selectbox(
                "Bloom's Level", blooms, index=blooms.index(q["bloom_level"]), key=f"qb_b_{qid}"
            )
            new_marks = c3.number_input("Marks", min_value=1, max_value=30, value=q["marks"], key=f"qb_m_{qid}")
            new_stat = c4.selectbox(
                "Status", ["Pending", "Approved", "Rejected"],
                index=["Pending", "Approved", "Rejected"].index(q["status"]), key=f"qb_s_{qid}"
            )

            if q["options"]:
                st.write("**Options:**")
                for o in q["options"]:
                    st.write(f"{'✅' if o['is_correct'] else '⬜'} ({o['label']}) {o['text']}")

            if q["sources"]:
                with st.expander("Source Passage & Verification Details"):
                    st.write("**Verification Notes:**", q["verification_notes"])
                    for src in q["sources"]:
                        st.info(f"Score: {src['score']:.2f} — {src['passage']}")

            b1, b2, b3 = st.columns(3)
            action = None
            if b1.button("Save & Update", key=f"qb_save_{qid}", type="primary"):
                action = "save"
            elif b2.button("Quick Approve", key=f"qb_app_{qid}"):
                action = "approve"
            elif b3.button("Delete Question", key=f"qb_del_{qid}"):
                action = "delete"

            if action == "save":
                with get_db() as db:
                    row = db.query(Question).filter(Question.id == qid).first()
                    if row:
                        row.question_text = new_text.strip()
                        row.reference_answer = new_ans.strip()
                        row.explanation = new_exp.strip()
                        row.difficulty = new_diff
                        row.bloom_level = new_bloom
                        row.marks = int(new_marks)
                        row.status = new_stat
                st.success("Question updated.")
                st.rerun()
            elif action == "approve":
                with get_db() as db:
                    row = db.query(Question).filter(Question.id == qid).first()
                    if row:
                        row.status = "Approved"
                st.success("Approved.")
                st.rerun()
            elif action == "delete":
                with get_db() as db:
                    row = db.query(Question).filter(Question.id == qid).first()
                    if row:
                        db.delete(row)
                st.warning("Deleted.")
                st.rerun()