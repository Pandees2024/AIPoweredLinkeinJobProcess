"""
Job Application AI Agent — Streamlit App
Uses Claude Sonnet + LinkedIn MCP for end-to-end job search & application.
"""

import streamlit as st
import anthropic
import json
import time
from datetime import datetime
from utils.agent import run_job_agent, run_resume_tailor, run_cover_letter
from utils.linkedin_mcp import LinkedInMCPClient
from utils.state import init_session_state

st.set_page_config(
    page_title="Job Application Agent",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Custom CSS ───────────────────────────────────────────────────────────────
st.markdown("""
<style>
  @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600&family=DM+Mono:wght@400;500&display=swap');

  html, body, [class*="css"] { font-family: 'DM Sans', sans-serif; }

  .main-header {
    background: linear-gradient(135deg, #0f172a 0%, #1e3a5f 100%);
    padding: 2rem 2.5rem;
    border-radius: 16px;
    margin-bottom: 2rem;
    color: white;
  }
  .main-header h1 { font-size: 2rem; font-weight: 600; margin: 0; letter-spacing: -0.5px; }
  .main-header p  { font-size: 0.95rem; opacity: 0.7; margin: 0.4rem 0 0; }

  .job-card {
    border: 1px solid #e2e8f0;
    border-radius: 12px;
    padding: 1.2rem 1.5rem;
    margin-bottom: 1rem;
    background: white;
    transition: box-shadow 0.2s;
    cursor: pointer;
  }
  .job-card:hover { box-shadow: 0 4px 20px rgba(0,0,0,0.08); }
  .job-card .company { font-size: 0.8rem; color: #64748b; font-weight: 500; text-transform: uppercase; letter-spacing: 0.5px; }
  .job-card .title { font-size: 1.1rem; font-weight: 600; color: #0f172a; margin: 0.25rem 0; }
  .job-card .meta  { font-size: 0.85rem; color: #94a3b8; }

  .score-badge {
    display: inline-block;
    padding: 2px 10px;
    border-radius: 20px;
    font-size: 0.78rem;
    font-weight: 600;
    margin-left: 8px;
  }
  .score-high  { background: #dcfce7; color: #166534; }
  .score-mid   { background: #fef9c3; color: #854d0e; }
  .score-low   { background: #fee2e2; color: #991b1b; }

  .agent-log {
    font-family: 'DM Mono', monospace;
    font-size: 0.8rem;
    background: #0f172a;
    color: #94a3b8;
    border-radius: 10px;
    padding: 1rem;
    max-height: 280px;
    overflow-y: auto;
    line-height: 1.6;
  }
  .agent-log .tool-call  { color: #7dd3fc; }
  .agent-log .tool-result{ color: #86efac; }
  .agent-log .thinking   { color: #c4b5fd; }
  .agent-log .error      { color: #fca5a5; }

  .step-pill {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 4px 14px;
    border-radius: 20px;
    font-size: 0.82rem;
    font-weight: 500;
  }
  .step-done    { background: #dcfce7; color: #166534; }
  .step-running { background: #dbeafe; color: #1e40af; }
  .step-pending { background: #f1f5f9; color: #64748b; }

  div[data-testid="stTextArea"] textarea {
    font-family: 'DM Mono', monospace;
    font-size: 0.85rem;
  }
</style>
""", unsafe_allow_html=True)

# ── Session State Init ────────────────────────────────────────────────────────
init_session_state()

# ── Sidebar: Config ───────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("### ⚙️ Configuration")

    api_key = st.text_input(
        "Anthropic API Key",
        type="password",
        value=st.session_state.get("api_key", ""),
        help="Your Anthropic API key (sk-ant-...)"
    )
    if api_key:
        st.session_state.api_key = api_key

    linkedin_token = st.text_input(
        "LinkedIn Access Token",
        type="password",
        value=st.session_state.get("linkedin_token", ""),
        help="OAuth token for LinkedIn MCP"
    )
    if linkedin_token:
        st.session_state.linkedin_token = linkedin_token

    st.markdown("---")
    st.markdown("### 📊 Session Stats")
    st.metric("Jobs Found",      st.session_state.get("jobs_found", 0))
    st.metric("Applications",    st.session_state.get("applied_count", 0))
    st.metric("Drafts Saved",    st.session_state.get("drafts_count", 0))

    st.markdown("---")
    if st.button("🗑️ Clear Session", use_container_width=True):
        for key in list(st.session_state.keys()):
            if key not in ["api_key", "linkedin_token"]:
                del st.session_state[key]
        st.rerun()

# ── Main Header ───────────────────────────────────────────────────────────────
st.markdown("""
<div class="main-header">
  <h1>🎯 Job Application Agent</h1>
  <p>AI-powered end-to-end job search · resume tailoring · applications via LinkedIn</p>
</div>
""", unsafe_allow_html=True)

# ── Tabs ──────────────────────────────────────────────────────────────────────
tab1, tab2, tab3, tab4 = st.tabs(["🔍 Search & Match", "📝 Tailor Resume", "✉️ Cover Letter", "📋 Application Log"])

# ════════════════════════════════════════════════════════════════════════════════
# TAB 1 — Search & Match
# ════════════════════════════════════════════════════════════════════════════════
with tab1:
    col1, col2 = st.columns([2, 1])

    with col1:
        st.markdown("#### Job Search Criteria")
        job_title   = st.text_input("Job Title / Role", placeholder="e.g. Senior ML Engineer, Product Manager")
        location    = st.text_input("Location",         placeholder="e.g. Singapore, Remote, London")
        experience  = st.selectbox("Experience Level",  ["Any", "Entry Level", "Mid Level", "Senior", "Director", "Executive"])
        keywords    = st.text_input("Keywords",         placeholder="e.g. Python, LLM, Fintech, Series B")
        max_results = st.slider("Max jobs to fetch", 5, 50, 20)

    with col2:
        st.markdown("#### Your Profile")
        resume_text = st.text_area(
            "Paste your resume / LinkedIn summary",
            height=260,
            placeholder="Paste your experience, skills, and background here...",
            value=st.session_state.get("resume_text", ""),
        )
        if resume_text:
            st.session_state.resume_text = resume_text

    st.markdown("---")

    col_btn1, col_btn2, _ = st.columns([1, 1, 3])
    search_clicked = col_btn1.button("🚀 Search & Rank Jobs", type="primary", use_container_width=True)
    auto_apply_on  = col_btn2.checkbox("Auto-save top matches", value=False)

    # Agent log expander
    log_container = st.expander("🤖 Agent Activity Log", expanded=False)

    if search_clicked:
        if not st.session_state.get("api_key"):
            st.error("Please enter your Anthropic API key in the sidebar.")
        elif not job_title:
            st.warning("Enter a job title to search.")
        else:
            with log_container:
                log_area = st.empty()

            progress = st.progress(0, text="Agent starting...")
            results_placeholder = st.empty()

            log_lines = []

            def log(msg, kind="thinking"):
                ts = datetime.now().strftime("%H:%M:%S")
                css_class = {"thinking": "thinking", "tool": "tool-call", "result": "tool-result", "error": "error"}.get(kind, "thinking")
                log_lines.append(f'<span class="{css_class}">[{ts}] {msg}</span>')
                with log_container:
                    log_area.markdown(
                        f'<div class="agent-log">{"<br>".join(log_lines)}</div>',
                        unsafe_allow_html=True
                    )

            log("Initialising Claude Sonnet agent...", "thinking")
            progress.progress(10, "Connecting to LinkedIn MCP...")

            jobs, agent_trace = run_job_agent(
                api_key=st.session_state.api_key,
                linkedin_token=st.session_state.get("linkedin_token", ""),
                job_title=job_title,
                location=location,
                experience=experience,
                keywords=keywords,
                resume_text=st.session_state.get("resume_text", ""),
                max_results=max_results,
                log_callback=log,
                progress_callback=lambda p, msg: progress.progress(p, msg),
            )

            st.session_state.jobs = jobs
            st.session_state.jobs_found = len(jobs)
            progress.progress(100, f"Found {len(jobs)} matching jobs!")
            time.sleep(0.5)
            progress.empty()

            st.rerun()

    # Display results
    if st.session_state.get("jobs"):
        jobs = st.session_state.jobs
        st.markdown(f"### {len(jobs)} Jobs Found")

        for i, job in enumerate(jobs):
            score = job.get("match_score", 0)
            badge_class = "score-high" if score >= 75 else ("score-mid" if score >= 50 else "score-low")

            with st.container():
                st.markdown(f"""
                <div class="job-card">
                  <div class="company">{job.get('company','')}</div>
                  <div class="title">{job.get('title','')}
                    <span class="score-badge {badge_class}">{score}% match</span>
                  </div>
                  <div class="meta">📍 {job.get('location','')} &nbsp;·&nbsp; 🕐 {job.get('posted','')}</div>
                  <div style="margin-top:0.5rem;font-size:0.87rem;color:#475569">{job.get('summary','')[:200]}...</div>
                </div>
                """, unsafe_allow_html=True)

                col_a, col_b, col_c, _ = st.columns([1, 1, 1, 3])
                if col_a.button("📝 Tailor Resume", key=f"tailor_{i}"):
                    st.session_state.selected_job = job
                    st.session_state.active_tab   = "tailor"
                    st.rerun()
                if col_b.button("✉️ Cover Letter", key=f"cover_{i}"):
                    st.session_state.selected_job = job
                    st.session_state.active_tab   = "cover"
                    st.rerun()
                if col_c.button("💾 Save Job", key=f"save_{i}"):
                    if job not in st.session_state.get("saved_jobs", []):
                        st.session_state.setdefault("saved_jobs", []).append(job)
                        st.session_state.drafts_count = st.session_state.get("drafts_count", 0) + 1
                        st.toast(f"Saved: {job['title']} at {job['company']}", icon="💾")


# ════════════════════════════════════════════════════════════════════════════════
# TAB 2 — Tailor Resume
# ════════════════════════════════════════════════════════════════════════════════
with tab2:
    st.markdown("#### Tailor Resume for a Specific Job")

    selected_job = st.session_state.get("selected_job")

    if selected_job:
        st.info(f"**Selected:** {selected_job['title']} @ {selected_job['company']}")

    col1, col2 = st.columns(2)
    with col1:
        jd_input = st.text_area(
            "Job Description",
            height=300,
            value=selected_job.get("description", "") if selected_job else "",
            placeholder="Paste the full job description here..."
        )
    with col2:
        resume_input = st.text_area(
            "Your Resume",
            height=300,
            value=st.session_state.get("resume_text", ""),
            placeholder="Paste your resume..."
        )

    style = st.selectbox("Tailoring Style", ["ATS-Optimised", "Narrative", "Technical Deep-Dive", "Executive Summary"])
    if st.button("✨ Tailor with AI", type="primary"):
        if not st.session_state.get("api_key"):
            st.error("API key required.")
        elif not jd_input or not resume_input:
            st.warning("Provide both job description and resume.")
        else:
            with st.spinner("Claude is tailoring your resume..."):
                tailored = run_resume_tailor(
                    api_key=st.session_state.api_key,
                    resume=resume_input,
                    job_description=jd_input,
                    style=style,
                )
            st.session_state.tailored_resume = tailored

    if st.session_state.get("tailored_resume"):
        st.markdown("#### ✅ Tailored Resume")
        st.text_area("Copy this resume", value=st.session_state.tailored_resume, height=400)
        col_d, col_c = st.columns(2)
        col_d.download_button("⬇️ Download .txt", st.session_state.tailored_resume, file_name="tailored_resume.txt")
        if col_c.button("➡️ Use for Cover Letter"):
            st.session_state.active_tab = "cover"
            st.rerun()


# ════════════════════════════════════════════════════════════════════════════════
# TAB 3 — Cover Letter
# ════════════════════════════════════════════════════════════════════════════════
with tab3:
    st.markdown("#### Generate Personalised Cover Letter")

    selected_job = st.session_state.get("selected_job")
    if selected_job:
        st.info(f"**Selected:** {selected_job['title']} @ {selected_job['company']}")

    col1, col2 = st.columns(2)
    with col1:
        cl_jd   = st.text_area("Job Description", height=250,
                                value=selected_job.get("description","") if selected_job else "",
                                placeholder="Paste job description...")
        cl_name = st.text_input("Hiring Manager Name", placeholder="e.g. Sarah Chen (optional)")
    with col2:
        cl_resume = st.text_area("Your Resume / Background", height=250,
                                  value=st.session_state.get("resume_text",""),
                                  placeholder="Paste your resume...")
        cl_tone   = st.selectbox("Tone", ["Professional", "Enthusiastic", "Concise", "Storytelling"])

    cl_extra = st.text_area("Additional context (optional)",
                             placeholder="Mention a specific project, referral, company news, etc.",
                             height=80)

    if st.button("✉️ Generate Cover Letter", type="primary"):
        if not st.session_state.get("api_key"):
            st.error("API key required.")
        elif not cl_jd or not cl_resume:
            st.warning("Provide job description and resume.")
        else:
            with st.spinner("Writing your cover letter..."):
                cover = run_cover_letter(
                    api_key=st.session_state.api_key,
                    resume=cl_resume,
                    job_description=cl_jd,
                    tone=cl_tone,
                    hiring_manager=cl_name,
                    extra_context=cl_extra,
                    company=selected_job.get("company","") if selected_job else "",
                    job_title=selected_job.get("title","") if selected_job else "",
                )
            st.session_state.cover_letter = cover

    if st.session_state.get("cover_letter"):
        st.markdown("#### ✅ Your Cover Letter")
        st.text_area("Cover letter", value=st.session_state.cover_letter, height=420)
        st.download_button("⬇️ Download .txt", st.session_state.cover_letter, file_name="cover_letter.txt")


# ════════════════════════════════════════════════════════════════════════════════
# TAB 4 — Application Log
# ════════════════════════════════════════════════════════════════════════════════
with tab4:
    st.markdown("#### Application Tracker")

    saved = st.session_state.get("saved_jobs", [])
    applied = st.session_state.get("applied_jobs", [])

    col1, col2, col3 = st.columns(3)
    col1.metric("Saved",   len(saved))
    col2.metric("Applied", len(applied))
    col3.metric("Pending Follow-up", max(0, len(applied) - len(st.session_state.get("followed_up", []))))

    st.markdown("---")

    if saved:
        st.markdown("##### 💾 Saved Jobs")
        for job in saved:
            st.markdown(f"- **{job['title']}** at {job['company']} — {job.get('location','')} `{job.get('match_score',0)}% match`")

    if applied:
        st.markdown("##### ✅ Applied Jobs")
        for entry in applied:
            st.markdown(f"- **{entry['title']}** at {entry['company']} — applied {entry.get('applied_at','')}")

    if not saved and not applied:
        st.info("No jobs tracked yet. Search for jobs and save or apply from the Search tab.")
