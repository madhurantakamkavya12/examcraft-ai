
import streamlit as st


def render() -> None:
    nav_l, nav_r1, nav_r2 = st.columns([6, 1.3, 1.5])
    with nav_l:
        st.markdown("### 🎓 ExamCraft AI")
    with nav_r1:
        if st.button("Login", use_container_width=True):
            st.session_state["page"] = "login"
            st.rerun()
    with nav_r2:
        if st.button("Get Started", type="primary", use_container_width=True):
            st.session_state["page"] = "register"
            st.rerun()

    st.markdown(
        """
        <div class="ec-hero">
            <h1 style="margin:0;font-size:2.3rem;">Intelligent, Syllabus-Aware Examination & Adaptive Assessment</h1>
            <p style="font-size:1.08rem;opacity:0.93;max-width:780px;margin-top:0.8rem;">
                Upload academic materials, extract structured syllabi, generate RAG-verified questions with
                Bloom's taxonomy & duplicate detection, balance exam coverage, and empower students with
                AI-assisted feedback and personalized revision plans.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown(
            """
            <div class="ec-card">
                <h4>📚 Syllabus-Grounded RAG</h4>
                <p>Extracts units & topics from PDFs/TXTs via PyMuPDF and verifies every generated question against retrieved source passages.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with c2:
        st.markdown(
            """
            <div class="ec-card">
                <h4>⚖️ Smart Coverage & Balance</h4>
                <p>Detects missing syllabus topics, enforces difficulty distributions, flags semantic duplicates, and exports structured PDF papers.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with c3:
        st.markdown(
            """
            <div class="ec-card">
                <h4>🎯 Adaptive Evaluation</h4>
                <p>Rubric-based AI grading for descriptive answers with educator oversight, plus topic-level analytics & targeted revision.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("### How It Works")
    s1, s2, s3, s4 = st.columns(4)
    s1.info("**1. Upload & Analyze**\nIngest course PDFs/TXTs and structure units & topics.")
    s2.info("**2. Generate & Verify**\nCreate MCQs/descriptive items with source proof & dedup.")
    s3.info("**3. Balance & Publish**\nVerify syllabus coverage, export PDF, and publish timed exams.")
    s4.info("**4. Grade & Adapt**\nReview AI-suggested marks and unlock student revision paths.")

    b1, b2 = st.columns(2)
    with b1:
        st.markdown(
            """
            <div class="ec-card">
                <h4>👩‍🏫 For Educators</h4>
                <ul>
                    <li>Automated question generation mapped to Bloom's Taxonomy</li>
                    <li>Source-passage verification & duplicate detection before approval</li>
                    <li>Unit-wise syllabus coverage analyzer & difficulty balancer</li>
                    <li>Human-in-the-loop AI grading review before result release</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with b2:
        st.markdown(
            """
            <div class="ec-card">
                <h4>👨‍🎓 For Students</h4>
                <ul>
                    <li>Distraction-free timed examination portal</li>
                    <li>Constructive rubric feedback & missing-concept highlights</li>
                    <li>Topic, unit, and difficulty performance analytics</li>
                    <li>Personalized revision passages & targeted practice questions</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.divider()
    st.caption("ExamCraft AI — Syllabus-Aware Examination Generation & Adaptive Assessment Platform")