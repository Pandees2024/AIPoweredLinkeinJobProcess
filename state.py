"""Session state initializer."""

import streamlit as st


def init_session_state():
    defaults = {
        "api_key":        "",
        "linkedin_token": "",
        "resume_text":    "",
        "jobs":           [],
        "jobs_found":     0,
        "saved_jobs":     [],
        "applied_jobs":   [],
        "followed_up":    [],
        "applied_count":  0,
        "drafts_count":   0,
        "selected_job":   None,
        "tailored_resume":"",
        "cover_letter":   "",
        "active_tab":     "search",
        "agent_log":      [],
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v
