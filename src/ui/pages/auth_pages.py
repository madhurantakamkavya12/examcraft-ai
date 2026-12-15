import streamlit as st
from src.database.connection import get_db
from src.services.auth_service import authenticate_user, register_user


def render_login() -> None:
    col_back, _ = st.columns([1.5, 6])
    with col_back:
        if st.button("← Back to Home"):
            st.session_state["page"] = "landing"
            st.rerun()

    _, mid, _ = st.columns([1, 2, 1])
    with mid:
        st.markdown("## Sign In to ExamCraft AI")
        with st.form("login_form"):
            email = st.text_input("Email Address", placeholder="you@university.edu")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Sign In", type="primary", use_container_width=True)

        if submitted:
            logged_user = None
            err_msg = None
            with get_db() as db:
                ok, msg, user = authenticate_user(db, email, password)
                if ok and user:
                    logged_user = {
                        "id": user.id,
                        "full_name": user.full_name,
                        "email": user.email,
                        "role": user.role,
                        "institution": user.institution,
                    }
                else:
                    err_msg = msg

            if logged_user:
                st.session_state["user"] = logged_user
                st.session_state["page"] = (
                    "educator_dashboard" if logged_user["role"] == "educator" else "student_dashboard"
                )
                st.rerun()
            else:
                st.error(err_msg)

        if st.button("Don't have an account? Register here", use_container_width=True):
            st.session_state["page"] = "register"
            st.rerun()


def render_register() -> None:
    col_back, _ = st.columns([1.5, 6])
    with col_back:
        if st.button("← Back to Home"):
            st.session_state["page"] = "landing"
            st.rerun()

    _, mid, _ = st.columns([1, 2, 1])
    with mid:
        st.markdown("## Create Your ExamCraft AI Account")
        with st.form("register_form"):
            full_name = st.text_input("Full Name")
            email = st.text_input("Email Address")
            role = st.selectbox("Account Role", ["educator", "student"], format_func=str.title)
            institution = st.text_input("Institution Name", value="ExamCraft Institute")
            password = st.text_input("Password (min 6 chars)", type="password")
            confirm = st.text_input("Confirm Password", type="password")
            submitted = st.form_submit_button("Create Account", type="primary", use_container_width=True)

        if submitted:
            if password != confirm:
                st.error("Passwords do not match.")
            else:
                reg_ok = False
                reg_msg = ""
                with get_db() as db:
                    reg_ok, reg_msg, _ = register_user(db, full_name, email, password, role, institution)
                if reg_ok:
                    st.success(reg_msg)
                    st.session_state["page"] = "login"
                    st.rerun()
                else:
                    st.error(reg_msg)

        if st.button("Already registered? Sign In", use_container_width=True):
            st.session_state["page"] = "login"
            st.rerun()