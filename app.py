import streamlit as st
from src.database.connection import check_db_connection, init_db
from src.ui.pages import (
    answer_evaluation,
    auth_pages,
    content_analysis,
    document_upload,
    educator_dashboard,
    exam_creation,
    exam_interface,
    landing,
    learning_recommendations,
    performance_analytics,
    profile_settings,
    question_bank,
    question_gen,
    student_dashboard,
    syllabus_coverage,
)
from src.ui.styles import inject_custom_css

st.set_page_config(
    page_title="ExamCraft AI",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_custom_css()

try:
    init_db()
except Exception as db_exc:
    st.error(
        f"Database connection failed: {db_exc}\n\n"
        "Ensure PostgreSQL is running and DATABASE_URL in `.env` is valid "
        "(or set `DATABASE_URL=sqlite:///./data/examcraft.db` in `.env` for local testing)."
    )
    st.stop()

if "page" not in st.session_state:
    st.session_state["page"] = "landing"

user = st.session_state.get("user")

if user:
    with st.sidebar:
        st.markdown("## 🎓 ExamCraft AI")
        st.caption(f"{user['full_name']} ({user['role'].title()})")
        st.divider()

        if user["role"] == "educator":
            nav_items = [
                ("educator_dashboard", "📊 Dashboard"),
                ("document_upload", "📄 Document Upload"),
                ("content_analysis", "🧠 Syllabus Analysis"),
                ("question_gen", "✨ AI Question Gen"),
                ("question_bank", "🗂️ Question Bank"),
                ("exam_creation", "📝 Create Exam"),
                ("syllabus_coverage", "📈 Coverage Analyzer"),
                ("answer_evaluation", "✅ Answer Evaluation"),
                ("profile_settings", "⚙️ Profile & Settings"),
            ]
        else:
            nav_items = [
                ("student_dashboard", "📊 Dashboard"),
                ("exam_interface", "📝 Take Examination"),
                ("performance_analytics", "📈 Performance Analytics"),
                ("learning_recommendations", "🎯 Revision & Practice"),
                ("profile_settings", "⚙️ Profile & Settings"),
            ]

        for page_key, label in nav_items:
            if st.button(label, key=f"nav_{page_key}", use_container_width=True):
                st.session_state["page"] = page_key
                st.rerun()

        st.divider()
        db_ok, _ = check_db_connection()
        st.caption(f"DB: {'Connected' if db_ok else 'Disconnected'}")
        if st.button("🚪 Logout", use_container_width=True):
            st.session_state.clear()
            st.session_state["page"] = "landing"
            st.rerun()

PAGE_MAP = {
    "landing": landing.render,
    "login": auth_pages.render_login,
    "register": auth_pages.render_register,
    "educator_dashboard": educator_dashboard.render,
    "student_dashboard": student_dashboard.render,
    "document_upload": document_upload.render,
    "content_analysis": content_analysis.render,
    "question_gen": question_gen.render,
    "question_bank": question_bank.render,
    "exam_creation": exam_creation.render,
    "syllabus_coverage": syllabus_coverage.render,
    "exam_interface": exam_interface.render,
    "answer_evaluation": answer_evaluation.render,
    "performance_analytics": performance_analytics.render,
    "learning_recommendations": learning_recommendations.render,
    "profile_settings": profile_settings.render,
}

current_page = st.session_state.get("page", "landing")
if not user and current_page not in ("landing", "login", "register"):
    current_page = "login"

PAGE_MAP.get(current_page, landing.render)()