import streamlit as st
from src.database.connection import get_db
from src.database.models import Subject, Topic
from src.services.ai_service import AIServiceError
from src.services.question_service import generate_and_verify_questions, save_question_to_bank
from src.services.vector_service import VectorService
from src.ui.components import require_role, status_badge, verification_badge


def render() -> None:
    user = require_role("educator")
    if not user:
        return

    st.title("AI Question Generation & Source Verification")
    st.caption("Generate syllabus-aware questions via RAG, verify against source passages, and detect duplicates.")

    vector_svc = VectorService()

    with get_db() as db:
        subjects = db.query(Subject).order_by(Subject.name).all()
        subj_list = [{"id": s.id, "name": s.name} for s in subjects]

    if not subj_list:
        st.info("Create a subject and upload academic materials first.")
        return

    subj_names = [s["name"] for s in subj_list]
    active_sid = st.session_state.get("active_subject_id")
    default_idx = next((i for i, s in enumerate(subj_list) if s["id"] == active_sid), 0)
    subj_name = st.selectbox("Subject", subj_names, index=default_idx)
    subject_id = next(s["id"] for s in subj_list if s["name"] == subj_name)
    st.session_state["active_subject_id"] = subject_id

    with get_db() as db:
        topics = (
            db.query(Topic)
            .filter(Topic.subject_id == subject_id)
            .order_by(Topic.unit_number, Topic.id)
            .all()
        )
        topic_map = {f"Unit {t.unit_number} ({t.unit_title}) — {t.topic_name}": t.id for t in topics}

    if not topic_map:
        st.warning("No syllabus topics found for this subject. Extract or add topics in Syllabus Analysis first.")
        return

    chosen_topic_label = st.selectbox("Unit & Topic", list(topic_map.keys()))
    topic_id = topic_map[chosen_topic_label]

    c1, c2, c3, c4 = st.columns(4)
    q_type = c1.selectbox("Question Type", ["MCQ", "Short Answer", "Long Answer", "Application"])
    difficulty = c2.selectbox("Difficulty", ["Easy", "Medium", "Hard"])
    num_q = c3.number_input("Count", min_value=1, max_value=10, value=3)
    marks = c4.number_input("Marks / Question", min_value=1, max_value=20, value=2 if q_type == "MCQ" else 5)

    if st.button("Generate & Verify Questions", type="primary"):
        with st.spinner("Retrieving relevant document passages, generating questions, verifying sources, and checking duplicates..."):
            try:
                with get_db() as db:
                    topic = db.query(Topic).filter(Topic.id == topic_id).first()
                    drafts = generate_and_verify_questions(
                        db=db,
                        vector_service=vector_svc,
                        subject_id=subject_id,
                        subject_name=subj_name,
                        topic=topic,
                        question_type=q_type,
                        difficulty=difficulty,
                        num_questions=int(num_q),
                        marks=int(marks),
                    )
                    st.session_state["generated_drafts"] = {
                        "subject_id": subject_id,
                        "topic_id": topic_id,
                        "items": drafts,
                    }
                st.success(f"Generated {len(drafts)} question(s). Review verification & similarity below before saving.")
            except (AIServiceError, ValueError) as exc:
                st.error(str(exc))

    draft_bundle = st.session_state.get("generated_drafts")
    if draft_bundle and draft_bundle["items"]:
        st.divider()
        st.subheader("Review Generated Questions Before Saving")
        for idx, d in enumerate(list(draft_bundle["items"])):
            dup = d["duplicate_check"]
            with st.container(border=True):
                badges = (
                    verification_badge(d["verification_status"])
                    + status_badge(d["difficulty"], "indigo")
                    + status_badge(f"Bloom: {d['bloom_level']}", "indigo")
                )
                st.markdown(badges, unsafe_allow_html=True)

                if dup["is_duplicate_warning"]:
                    st.warning(
                        f"⚠️ {dup['severity']} (Similarity: {dup['similarity_score']:.2f}) "
                        f"with existing Question #{dup['matched_question_id']}: \"{dup['matched_question_text']}\""
                    )

                edited_q = st.text_area("Question Text", value=d["question_text"], key=f"dq_{idx}")
                edited_ans = st.text_area("Reference Answer", value=d["reference_answer"], key=f"da_{idx}")
                c_diff, c_bloom = st.columns(2)
                edited_diff = c_diff.selectbox(
                    "Difficulty",
                    ["Easy", "Medium", "Hard"],
                    index=["Easy", "Medium", "Hard"].index(d["difficulty"]),
                    key=f"dd_{idx}",
                )
                blooms = ["Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create"]
                edited_bloom = c_bloom.selectbox(
                    "Bloom's Level", blooms, index=blooms.index(d["bloom_level"]), key=f"db_{idx}"
                )

                if d["options"]:
                    for o in d["options"]:
                        mark = "✅" if o["is_correct"] else "⬜"
                        st.markdown(f"- {mark} **({o['label']})** {o['text']}")

                with st.expander("🔍 Inspect Source Evidence & Verification Notes"):
                    st.write("**Verification Reasoning:**", d["verification_notes"])
                    st.write("**Supporting Quote:**", d.get("supporting_quote") or "N/A")
                    st.info(d.get("source_passage", "No passage available."))

                b1, b2, b3 = st.columns(3)
                save_status = None
                discard_clicked = False
                if b1.button("Approve & Save", key=f"app_{idx}", type="primary"):
                    save_status = "Approved"
                elif b2.button("Save as Pending", key=f"pend_{idx}"):
                    save_status = "Pending"
                elif b3.button("Discard", key=f"disc_{idx}"):
                    discard_clicked = True

                if discard_clicked:
                    draft_bundle["items"].pop(idx)
                    st.rerun()

                if save_status:
                    d["question_text"] = edited_q
                    d["reference_answer"] = edited_ans
                    d["difficulty"] = edited_diff
                    d["bloom_level"] = edited_bloom
                    with get_db() as db:
                        save_question_to_bank(
                            db=db,
                            vector_service=vector_svc,
                            subject_id=draft_bundle["subject_id"],
                            topic_id=draft_bundle["topic_id"],
                            user_id=user["id"],
                            draft=d,
                            status=save_status,
                        )
                    draft_bundle["items"].pop(idx)
                    st.success(f"Saved question as {save_status}.")
                    st.rerun()