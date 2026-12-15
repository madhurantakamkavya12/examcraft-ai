import streamlit as st
from src.database.connection import get_db
from src.database.models import Document, Subject, Topic
from src.services.ai_service import AIServiceError, extract_syllabus_from_text
from src.ui.components import require_role


def render() -> None:
    user = require_role("educator")
    if not user:
        return

    st.title("Academic Content Analysis & Syllabus Builder")
    st.caption("Extract structured units, topics, subtopics, and keywords using Gemini AI, or manage topics manually.")

    with get_db() as db:
        subjects = db.query(Subject).order_by(Subject.name).all()
        subj_list = [{"id": s.id, "name": s.name, "label": f"{s.name} ({s.code or 'N/A'})"} for s in subjects]

    if not subj_list:
        st.info("Please upload an academic document first.")
        return

    subj_labels = [s["label"] for s in subj_list]
    active_sid = st.session_state.get("active_subject_id")
    default_idx = next((i for i, s in enumerate(subj_list) if s["id"] == active_sid), 0)
    chosen_subj_label = st.selectbox("Select Subject", subj_labels, index=default_idx)
    chosen_subj = next(s for s in subj_list if s["label"] == chosen_subj_label)
    subject_id = chosen_subj["id"]
    subject_name = chosen_subj["name"]
    st.session_state["active_subject_id"] = subject_id

    with get_db() as db:
        docs = db.query(Document).filter(Document.subject_id == subject_id).order_by(Document.created_at.desc()).all()
        doc_list = [{"id": d.id, "label": f"{d.filename} ({d.page_count} pages, {d.chunk_count} chunks)"} for d in docs]

    if doc_list:
        doc_labels = [d["label"] for d in doc_list]
        chosen_doc_label = st.selectbox("Select Uploaded Document to Analyze", doc_labels)
        doc_id = next(d["id"] for d in doc_list if d["label"] == chosen_doc_label)

        if st.button("Extract Syllabus Structure with AI", type="primary"):
            extracted_count = 0
            err_msg = None
            with st.spinner("Analyzing academic document and extracting structured syllabus..."):
                try:
                    with get_db() as db:
                        doc = db.query(Document).filter(Document.id == doc_id).first()
                        res = extract_syllabus_from_text(doc.raw_text, subject_name)
                        for item in res.topics:
                            db.add(
                                Topic(
                                    subject_id=subject_id,
                                    document_id=doc.id,
                                    unit_number=item.unit_number,
                                    unit_title=item.unit_title,
                                    topic_name=item.topic_name,
                                    subtopics=item.subtopics,
                                    keywords=item.keywords,
                                    importance_weight=item.importance_weight,
                                )
                            )
                        extracted_count = len(res.topics)
                except AIServiceError as exc:
                    err_msg = str(exc)

            if err_msg:
                st.error(err_msg)
            else:
                st.success(f"Extracted and saved {extracted_count} syllabus topics.")
                st.rerun()
    else:
        st.warning("No documents uploaded for this subject yet. Upload one in Document Upload.")

    st.divider()
    st.subheader("Structured Syllabus Topics (Editable)")

    with st.expander("➕ Add Topic Manually"):
        with st.form("add_topic_form"):
            u_num = st.number_input("Unit Number", min_value=1, max_value=30, value=1)
            u_title = st.text_input("Unit Title", placeholder="e.g., Supervised Learning")
            t_name = st.text_input("Topic Name", placeholder="e.g., Decision Trees")
            kw_str = st.text_input("Keywords (comma-separated)", placeholder="entropy, gini, pruning")
            submitted_add = st.form_submit_button("Add Topic")

        if submitted_add:
            if u_title.strip() and t_name.strip():
                with get_db() as db:
                    db.add(
                        Topic(
                            subject_id=subject_id,
                            document_id=doc_list[0]["id"] if doc_list else None,
                            unit_number=int(u_num),
                            unit_title=u_title.strip(),
                            topic_name=t_name.strip(),
                            keywords=[k.strip() for k in kw_str.split(",") if k.strip()],
                        )
                    )
                st.success("Topic added.")
                st.rerun()
            else:
                st.error("Unit title and topic name are required.")

    with get_db() as db:
        topics = (
            db.query(Topic)
            .filter(Topic.subject_id == subject_id)
            .order_by(Topic.unit_number, Topic.id)
            .all()
        )
        topic_rows = [
            {
                "id": t.id,
                "unit_number": t.unit_number,
                "unit_title": t.unit_title,
                "topic_name": t.topic_name,
                "keywords": t.keywords or [],
            }
            for t in topics
        ]

    if not topic_rows:
        st.info("No topics extracted yet for this subject.")
        return

    for t in topic_rows:
        with st.expander(f"Unit {t['unit_number']}: {t['unit_title']} — {t['topic_name']}"):
            c1, c2, c3 = st.columns([1, 2, 2])
            new_u_num = c1.number_input("Unit #", min_value=1, value=t["unit_number"], key=f"unum_{t['id']}")
            new_u_title = c2.text_input("Unit Title", value=t["unit_title"], key=f"ut_{t['id']}")
            new_t_name = c3.text_input("Topic Name", value=t["topic_name"], key=f"tn_{t['id']}")
            new_kw = st.text_input(
                "Keywords (comma-separated)",
                value=", ".join(t["keywords"]),
                key=f"kw_{t['id']}",
            )
            b1, b2 = st.columns(2)
            if b1.button("Save Changes", key=f"save_t_{t['id']}"):
                with get_db() as db:
                    row = db.query(Topic).filter(Topic.id == t["id"]).first()
                    if row:
                        row.unit_number = int(new_u_num)
                        row.unit_title = new_u_title.strip()
                        row.topic_name = new_t_name.strip()
                        row.keywords = [k.strip() for k in new_kw.split(",") if k.strip()]
                st.success("Topic updated.")
                st.rerun()
            if b2.button("Delete Topic", key=f"del_t_{t['id']}"):
                with get_db() as db:
                    row = db.query(Topic).filter(Topic.id == t["id"]).first()
                    if row:
                        db.delete(row)
                st.warning("Topic deleted.")
                st.rerun()