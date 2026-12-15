import streamlit as st

ACADEMIC_CSS = """
<style>
    :root {
        --navy: #0F294A;
        --indigo: #3730A3;
        --violet: #6D28D9;
        --bg: #F8FAFC;
        --card: #FFFFFF;
        --border: #E2E8F0;
        --text: #1E293B;
        --muted: #64748B;
    }
    .stApp {
        background-color: var(--bg);
        color: var(--text);
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    }
    [data-testid="stSidebar"] {
        background: linear-gradient(180deg, #0F294A 0%, #1E1B4B 100%);
        color: #FFFFFF;
    }
    [data-testid="stSidebar"] * {
        color: #F1F5F9 !important;
    }
    [data-testid="stSidebar"] .stButton button {
        background-color: rgba(255, 255, 255, 0.12);
        border: 1px solid rgba(255, 255, 255, 0.22);
        color: #FFFFFF !important;
        border-radius: 8px;
        text-align: left;
    }
    [data-testid="stSidebar"] .stButton button:hover {
        background-color: rgba(255, 255, 255, 0.24);
    }
    .ec-card {
        background: var(--card);
        border: 1px solid var(--border);
        border-radius: 12px;
        padding: 1.15rem 1.25rem;
        box-shadow: 0 2px 8px rgba(15, 41, 74, 0.05);
        margin-bottom: 1rem;
    }
    .ec-hero {
        background: linear-gradient(135deg, #0F294A 0%, #3730A3 65%, #5B21B6 100%);
        color: #FFFFFF;
        border-radius: 16px;
        padding: 2.5rem;
        margin-bottom: 1.5rem;
        box-shadow: 0 10px 25px rgba(15, 41, 74, 0.18);
    }
    .ec-badge {
        display: inline-block;
        padding: 0.2rem 0.65rem;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 600;
        margin-right: 0.35rem;
    }
    .badge-green { background: #DCFCE7; color: #166534; }
    .badge-amber { background: #FEF3C7; color: #92400E; }
    .badge-red { background: #FEE2E2; color: #991B1B; }
    .badge-indigo { background: #E0E7FF; color: #3730A3; }
    .ec-metric-val {
        font-size: 1.85rem;
        font-weight: 700;
        color: #0F294A;
        line-height: 1.2;
    }
    .ec-metric-lbl {
        font-size: 0.85rem;
        color: #64748B;
        font-weight: 500;
    }
</style>
"""


def inject_custom_css() -> None:
    st.markdown(ACADEMIC_CSS, unsafe_allow_html=True)
