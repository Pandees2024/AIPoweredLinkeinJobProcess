# 🎯 Job Application AI Agent

End-to-end agentic job application workflow powered by **Claude Sonnet** + **LinkedIn MCP**, deployed on **Streamlit**.

---

## Architecture

```
Streamlit UI
    │
    ▼
Claude Sonnet Orchestrator (claude-sonnet-4-5)
    ├── LinkedIn MCP → job_search, profile_fetch, easy_apply, save_job
    ├── Resume Tailor (Claude API)
    └── Cover Letter Generator (Claude API)
    │
    ▼
Session State Store (jobs, drafts, applications log)
```

---

## Features

| Feature | Description |
|---|---|
| 🔍 Job Search | Searches LinkedIn via MCP with filters (title, location, experience, keywords) |
| 🧠 AI Ranking | Claude scores each job 0–100 against your resume |
| 📝 Resume Tailor | Rewrites your resume for each specific role (4 styles) |
| ✉️ Cover Letter | Generates personalised cover letters (4 tones) |
| 💾 Application Log | Tracks saved and applied jobs |
| 🤖 Agent Logs | Real-time view of tool calls and agent thinking |

---

## Setup

### 1. Clone & install

```bash
git clone <your-repo>
cd job_agent
pip install -r requirements.txt
```

### 2. Get credentials

**Anthropic API Key**
- Sign up at https://console.anthropic.com
- Create an API key (starts with `sk-ant-`)

**LinkedIn MCP Access Token**
- The app uses the LinkedIn MCP server at `https://linkedin.mcp.claude.com/mcp`
- Obtain an OAuth access token by authenticating through Claude.ai's connector settings
  OR set up your own LinkedIn OAuth app and exchange the code for a token
- Paste the Bearer token into the sidebar

### 3. Run locally

```bash
streamlit run app.py
```

Opens at http://localhost:8501

---

## Deploy to Streamlit Cloud

1. Push this folder to a GitHub repo
2. Go to https://share.streamlit.io → "New app"
3. Select your repo, set `app.py` as the entry point
4. Add secrets in the dashboard:

```toml
# .streamlit/secrets.toml  (DO NOT commit this file)
ANTHROPIC_API_KEY   = "sk-ant-..."
LINKEDIN_TOKEN      = "your-linkedin-oauth-token"
```

5. Update `app.py` to read from `st.secrets` (optional — or leave as sidebar input):

```python
import streamlit as st
api_key        = st.secrets.get("ANTHROPIC_API_KEY", "")
linkedin_token = st.secrets.get("LINKEDIN_TOKEN", "")
```

---

## LinkedIn MCP Setup

The LinkedIn MCP server (`linkedin-mcp`) provides these tools:

| Tool | Description |
|---|---|
| `linkedin_job_search` | Search jobs by title/location/filters |
| `linkedin_get_job` | Fetch full job details by ID |
| `linkedin_get_profile` | Fetch authenticated user's profile |
| `linkedin_easy_apply` | Submit Easy Apply application |
| `linkedin_save_job` | Save a job to the user's saved list |

The MCP server URL is set in `utils/linkedin_mcp.py`:
```python
LINKEDIN_MCP_URL = "https://linkedin.mcp.claude.com/mcp"
```

Update this to your actual MCP endpoint if self-hosting.

---

## Demo Mode

If no LinkedIn token is provided, the app uses **realistic mock data** so you can test all features (resume tailoring, cover letters, scoring) without authentication.

---

## Project Structure

```
job_agent/
├── app.py                    # Main Streamlit app
├── requirements.txt
├── .streamlit/
│   └── config.toml           # Streamlit theme config
└── utils/
    ├── __init__.py
    ├── agent.py              # Claude Sonnet orchestrator
    ├── linkedin_mcp.py       # LinkedIn MCP client wrapper
    └── state.py              # Streamlit session state init
```

---

## Customisation

**Add more agent tools** in `utils/agent.py` — e.g. scrape company info with web search:
```python
tools=[{"type": "web_search_20250305", "name": "web_search"}]
```

**Add more MCP servers** in the API call:
```python
mcp_servers=[linkedin_config, gmail_config]  # e.g. send application via Gmail
```

**Persist state** across sessions using a database (SQLite, Supabase) by replacing the `st.session_state` stores in `utils/state.py`.
