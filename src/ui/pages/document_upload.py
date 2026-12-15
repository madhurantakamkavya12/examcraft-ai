import pandas as pd
import streamlit as st
from src.database.connection import get_db
from src.database.models import Document, Subject
from src.services.document_service import delete_document, get_or_create_subject, save_uploaded_document
from src.services.vector_service import VectorService
from src.ui.components import require_role


def render() -> None:
    user = require_role("educator")
    if not user:
        return

    st.title("Document Upload & Management")
    st.caption("Upload PDF or TXT academic materials. Text is extracted via PyMuPDF and chunked for RAG.")

    vector_svc = VectorService()

    with get_db() as db:
        subjects = db.query(Subject).order_by(Subject.name).all()
        subj_options = [s.name for s in subjects]

    with st.expander("Step 1: Select or Create Subject", expanded=True):
        default_mode_idx = 0 if subj_options else 1
        mode = st.radio(
            "Subject Selection",
            ["Existing Subject", "Create New Subject"],
            index=default_mode_idx,
            horizontal=True,
        )
        selected_subject_name = ""
        subject_code = ""
        subject_desc = ""

        if mode == "Existing Subject" and subj_options:
            selected_subject_name = st.selectbox("Select Subject", subj_options)
        else:
            if mode == "Existing Subject" and not subj_options:
                st.info("No existing subjects found yet — enter a new subject name below.")
            selected_subject_name = st.text_input("New Subject Name", placeholder="e.g., Operating Systems")
            c_code, c_desc = st.columns([1, 2])
            subject_code = c_code.text_input("Subject Code", placeholder="e.g., CS502")
            subject_desc = c_desc.text_input("Subject Description", placeholder="Optional description")

    uploaded_files = st.file_uploader(
        "Step 2: Upload Academic Documents (PDF or TXT)",
        type=["pdf", "txt"],
        accept_multiple_files=True,
    )

    if st.button("Process & Upload Documents", type="primary", disabled=not uploaded_files):
        if not selected_subject_name.strip():
            st.error("Please enter or select a subject name before uploading.")
        else:
            upload_results = []
            new_subj_id = None
            with st.spinner("Extracting text, chunking, and saving to database..."):
                with get_db() as db:
                    subj = get_or_create_subject(
                        db, selected_subject_name, subject_code, subject_desc, user["id"]
                    )
                    new_subj_id = subj.id
                    for uf in uploaded_files:
                        ok, msg, doc = save_uploaded_document(
                            db=db,
                            subject_id=subj.id,
                            user_id=user["id"],
                            filename=uf.name,
                            file_bytes=uf.getvalue(),
                            vector_service=vector_svc,
                        )
                        upload_results.append((ok, msg, doc.id if doc else None))

            if new_subj_id is not None:
                st.session_state["active_subject_id"] = new_subj_id
            for ok, msg, _ in upload_results:
                if ok:
                    st.success(msg)
                else:
                    st.error(msg)

            if any(ok for ok, _, _ in upload_results):
                st.session_state["last_upload_success"] = True

    if st.session_state.get("last_upload_success"):
        if st.button("Proceed to Syllabus Analysis →", type="primary"):
            st.session_state["last_upload_success"] = False
            st.session_state["page"] = "content_analysis"
            st.rerun()

    st.divider()
    st.subheader("Uploaded Documents")
    with get_db() as db:
        docs = db.query(Document).order_by(Document.created_at.desc()).all()
        doc_rows = [
            {
                "ID": d.id,
                "Filename": d.filename,
                "Subject": d.subject.name if d.subject else "N/A",
                "Type": d.file_type.upper(),
                "Pages": d.page_count,
                "Chunks": d.chunk_count,
                "Size (KB)": round(d.file_size_bytes / 1024, 1),
                "Uploaded At": d.created_at.strftime("%Y-%m-%d %H:%M"),
            }
            for d in docs
        ]

    if doc_rows:
        st.dataframe(pd.DataFrame(doc_rows), use_container_width=True, hide_index=True)
        doc_label_map = {f"#{r['ID']} — {r['Filename']} ({r['Subject']})": r["ID"] for r in doc_rows}
        chosen_lbl = st.selectbox("Select Document to Inspect or Delete", list(doc_label_map.keys()))
        chosen_id = doc_label_map[chosen_lbl]

        with get_db() as db:
            chosen_doc = db.query(Document).filter(Document.id == chosen_id).first()
            preview_fname = chosen_doc.filename if chosen_doc else ""
            preview_text = chosen_doc.raw_text[:4000] if chosen_doc else ""

        if preview_fname:
            with st.expander(f"Preview Extracted Text: {preview_fname}"):
                st.text_area("Extracted Content", preview_text, height=220, disabled=True)

        if st.button("Delete Selected Document", type="secondary"):
            with get_db() as db:
                ok, msg = delete_document(db, chosen_id, vector_svc)
            if ok:
                st.success(msg)
                st.rerun()
            else:
                st.error(msg)
    else:
        st.info("No documents uploaded yet.")