import streamlit as st


def metric_card(label: str, value: str | int | float, subtitle: str = "") -> None:
    st.markdown(
        f"""
        <div class="ec-card">
            <div class="ec-metric-lbl">{label}</div>
            <div class="ec-metric-val">{value}</div>
            <div style="font-size:0.78rem;color:#64748B;margin-top:0.25rem;">{subtitle}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def status_badge(text: str, variant: str = "indigo") -> str:
    cls_map = {
        "green": "badge-green",
        "amber": "badge-amber",
        "red": "badge-red",
        "indigo": "badge-indigo",
    }
    cls = cls_map.get(variant, "badge-indigo")
    return f'<span class="ec-badge {cls}">{text}</span>'


def verification_badge(status: str) -> str:
    if status == "Verified":
        return status_badge("Verified", "green")
    if status == "Needs Review":
        return status_badge("Needs Review", "amber")
    return status_badge("Insufficient Source Evidence", "red")


def require_role(expected_role: str) -> dict | None:
    user = st.session_state.get("user")
    if not user:
        st.warning("Please log in to access this page.")
        st.session_state["page"] = "login"
        st.rerun()
        return None
    if user.get("role") != expected_role:
        st.error(f"Access denied. This section is restricted to {expected_role.title()} accounts.")
        return None
    return user