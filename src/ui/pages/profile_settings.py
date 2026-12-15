import streamlit as st
from src.config import settings
from src.database.connection import check_db_connection, get_db
from src.services.auth_service import change_password, update_user_profile


def render() -> None:
    user = st.session_state.get("user")
    if not user:
        st.warning("Please log in.")
        return

    st.title("Profile & System Settings")

    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Account Profile")
        with st.form("profile_form"):
            full_name = st.text_input("Full Name", value=user["full_name"])
            institution = st.text_input("Institution", value=user["institution"])
            st.text_input("Email", value=user["email"], disabled=True)
            st.text_input("Role", value=user["role"].title(), disabled=True)
            submitted_prof = st.form_submit_button("Update Profile", type="primary")

        if submitted_prof:
            with get_db() as db:
                ok, msg = update_user_profile(db, user["id"], full_name, institution)
            if ok:
                st.session_state["user"]["full_name"] = full_name.strip()
                st.session_state["user"]["institution"] = institution.strip()
                st.success(msg)
            else:
                st.error(msg)

    with col2:
        st.subheader("Change Password")
        with st.form("password_form"):
            cur_pw = st.text_input("Current Password", type="password")
            new_pw = st.text_input("New Password", type="password")
            conf_pw = st.text_input("Confirm New Password", type="password")
            submitted_pw = st.form_submit_button("Update Password")

        if submitted_pw:
            if new_pw != conf_pw:
                st.error("New passwords do not match.")
            else:
                with get_db() as db:
                    ok, msg = change_password(db, user["id"], cur_pw, new_pw)
                (st.success if ok else st.error)(msg)

    if user["role"] == "educator":
        st.divider()
        st.subheader("System Diagnostics")
        db_ok, db_msg = check_db_connection()
        st.write("**Database:**", f"✅ {db_msg}" if db_ok else f"❌ {db_msg}")
        has_key = bool(settings.gemini_api_key and settings.gemini_api_key != "your_gemini_api_key_here")
        st.write(
            "**Google Gemini API Key:**",
            "✅ Configured" if has_key else "⚠️ Not Configured (set GEMINI_API_KEY in .env)",
        )
        st.write("**Gemini Model:**", settings.gemini_model)