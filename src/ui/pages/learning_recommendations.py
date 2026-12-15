import streamlit as st
from src.database.connection import get_db
from src.database.models import LearningRecommendation, Question, Topic
from src.services.ai_service import AIServiceError
from src.services.question_service import generate_and_verify_questions, save_question_to_bank
from src.services.vector_service import VectorService
from src.ui.components import require_role


def render() -> None:
    user = require_role("student")
    if not user:
        return

    st.title("Personalized Learning & Revision Recommendations")
    st.caption("Targeted revision guidance derived directly from your recorded topic performance.")

    vector_svc = VectorService()

    with get_db() as db:
        recs_db = (
            db.query(LearningRecommendation)
            .filter(LearningRecommendation.student_id == user["id"])
            .order_by(LearningRecommendation.status.asc(), LearningRecommendation.weakness_score.desc())
            .all()
        )
        recs = [
            {
                "id": r.id,
                "subject_id": r.subject_id,
                "topic_id": r.topic_id,
                "topic_name": r.topic.topic_name if r.topic else "General Topic",
                "subject_name": r.topic.subject.name if r.topic and r.topic.subject else "Subject",
                "status": r.status,
                "reason": r.reason,
                "recommended_difficulty": r.recommended_difficulty,
                "suggested_passage": r.suggested_passage or "",
            }
            for r in recs_db
        ]

    if not recs:
        st.info("No revision recommendations yet. Complete and receive released results from an examination first.")
        return

    for rec in recs:
        badge = "🔴 Needs Revision" if rec["status"] == "Active" else "🟢 Improved"

        with st.container(border=True):
            st.subheader(f"{badge} — {rec['subject_name']}: {rec['topic_name']}")
            st.write(rec["reason"])
            st.write(f"**Recommended Practice Difficulty:** {rec['recommended_difficulty']}")

            if rec["suggested_passage"]:
                with st.expander("📖 Recommended Study Passage from Course Material"):
                    st.info(rec["suggested_passage"])

            if rec["topic_id"] and rec["status"] == "Active":
                if st.button(f"Generate Practice Questions for '{rec['topic_name']}'", key=f"prac_{rec['id']}", type="primary"):
                    gen_err = None
                    with st.spinner("Generating targeted practice questions..."):
                        try:
                            with get_db() as db:
                                topic = db.query(Topic).filter(Topic.id == rec["topic_id"]).first()
                                drafts = generate_and_verify_questions(
                                    db=db,
                                    vector_service=vector_svc,
                                    subject_id=rec["subject_id"],
                                    subject_name=rec["subject_name"],
                                    topic=topic,
                                    question_type="MCQ",
                                    difficulty=rec["recommended_difficulty"],
                                    num_questions=2,
                                    marks=1,
                                )
                                for d in drafts:
                                    save_question_to_bank(
                                        db=db,
                                        vector_service=vector_svc,
                                        subject_id=rec["subject_id"],
                                        topic_id=rec["topic_id"],
                                        user_id=user["id"],
                                        draft=d,
                                        status="Approved",
                                        is_practice=True,
                                    )
                        except (AIServiceError, ValueError) as exc:
                            gen_err = str(exc)

                    if gen_err:
                        st.error(gen_err)
                    else:
                        st.success("Practice questions generated below!")
                        st.rerun()

    st.divider()
    st.subheader("Your Practice Questions")
    with get_db() as db:
        practice_qs_db = (
            db.query(Question)
            .filter(Question.is_practice.is_(True), Question.created_by == user["id"])
            .order_by(Question.created_at.desc())
            .limit(10)
            .all()
        )
        practice_qs = [
            {
                "id": pq.id,
                "difficulty": pq.difficulty,
                "question_text": pq.question_text,
                "reference_answer": pq.reference_answer,
                "explanation": pq.explanation or "",
                "options": [
                    {"label": o.option_label, "text": o.option_text}
                    for o in sorted(pq.options, key=lambda x: x.option_label)
                ],
            }
            for pq in practice_qs_db
        ]

    if not practice_qs:
        st.caption("Click 'Generate Practice Questions' on any active weak topic above.")
    else:
        for pq in practice_qs:
            with st.expander(f"[{pq['difficulty']}] {pq['question_text']}"):
                for opt in pq["options"]:
                    st.write(f"({opt['label']}) {opt['text']}")
                if st.checkbox("Reveal Answer & Explanation", key=f"rev_pq_{pq['id']}"):
                    st.success(f"Answer: {pq['reference_answer']}")
                    if pq["explanation"]:
                        st.write(pq["explanation"])