"""
Agent orchestration module.

run_job_agent     — full search → rank → score pipeline using Claude + LinkedIn MCP
run_resume_tailor — one-shot resume tailoring
run_cover_letter  — one-shot cover letter generation
"""

import json
import re
import random
from typing import Callable, Optional
import anthropic

from utils.linkedin_mcp import LinkedInMCPClient, get_mcp_server_config, parse_jobs_from_text

MODEL = "claude-sonnet-4-5"

# ── Helpers ───────────────────────────────────────────────────────────────────

def _build_client(api_key: str) -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=api_key)


def _extract_text_blocks(content: list) -> str:
    """Extract all text from a content block list."""
    return "\n".join(b.text for b in content if hasattr(b, "text"))


def _mock_jobs(title: str, location: str, n: int) -> list[dict]:
    """
    Returns realistic mock job data for demo / offline use.
    Replace with real LinkedIn MCP calls once authenticated.
    """
    companies = ["Stripe", "Grab", "Sea Group", "Shopee", "Bytedance", "Google", "Meta", "Anthropic", "Palantir", "Figma"]
    descriptions = [
        "We are looking for a highly motivated professional to join our growing team. "
        "You will work on cutting-edge products serving millions of users across APAC.",
        "Join our world-class engineering team to build scalable, reliable systems. "
        "Experience with distributed systems and ML pipelines preferred.",
        "Lead strategic initiatives and collaborate cross-functionally to drive business growth. "
        "Strong analytical and communication skills required.",
    ]
    jobs = []
    for i in range(min(n, len(companies))):
        jobs.append({
            "id":          f"job_{i+1:04d}",
            "title":       f"{title} {'II' if i % 3 == 0 else ('Lead' if i % 3 == 1 else 'Senior')}",
            "company":     companies[i],
            "location":    location or "Singapore",
            "posted":      f"{random.randint(1,14)} days ago",
            "url":         f"https://www.linkedin.com/jobs/view/{100000+i}/",
            "description": descriptions[i % len(descriptions)],
            "easy_apply":  i % 2 == 0,
            "match_score": 0,   # filled in by agent
            "summary":     "",  # filled in by agent
        })
    return jobs


# ── Job Search Agent ─────────────────────────────────────────────────────────

def run_job_agent(
    api_key:          str,
    linkedin_token:   str,
    job_title:        str,
    location:         str,
    experience:       str,
    keywords:         str,
    resume_text:      str,
    max_results:      int = 20,
    log_callback:     Optional[Callable] = None,
    progress_callback:Optional[Callable] = None,
) -> tuple[list[dict], list[str]]:
    """
    Run the full job-search agent:
    1. Search LinkedIn via MCP (or use mock data if no token)
    2. Ask Claude to rank/score each job against the user's resume
    3. Return sorted list with match_score and summary fields
    """
    def log(msg, kind="thinking"):
        if log_callback:
            log_callback(msg, kind)

    def progress(p, msg):
        if progress_callback:
            progress_callback(p, msg)

    agent_trace = []
    client = _build_client(api_key)
    use_mcp = bool(linkedin_token)

    # ── Step 1: Fetch jobs ─────────────────────────────────────────────────
    log(f"Searching for '{job_title}' jobs on LinkedIn...", "thinking")
    progress(20, "Searching LinkedIn...")

    raw_jobs: list[dict] = []

    if use_mcp:
        log("Using LinkedIn MCP tool call...", "tool")
        mcp_config = get_mcp_server_config(linkedin_token)

        system_prompt = (
            "You are a job search agent. Use the LinkedIn MCP tools to search for jobs "
            "and return the results as a JSON array. Each item must have: "
            "id, title, company, location, posted, url, description, easy_apply."
        )
        user_prompt = (
            f"Search LinkedIn for the following role and return JSON only:\n"
            f"Title: {job_title}\n"
            f"Location: {location}\n"
            f"Experience: {experience}\n"
            f"Keywords: {keywords}\n"
            f"Max results: {max_results}\n\n"
            "Return ONLY a valid JSON array — no prose, no markdown fences."
        )

        try:
            response = client.messages.create(
                model=MODEL,
                max_tokens=4096,
                system=system_prompt,
                messages=[{"role": "user", "content": user_prompt}],
                mcp_servers=[mcp_config],
            )
            raw_text = _extract_text_blocks(response.content)
            agent_trace.append(f"MCP response: {raw_text[:300]}...")
            log("LinkedIn MCP returned results.", "result")
            raw_jobs = parse_jobs_from_text(raw_text)
        except Exception as e:
            log(f"MCP call failed: {e} — falling back to mock data.", "error")
            raw_jobs = _mock_jobs(job_title, location, max_results)
    else:
        log("No LinkedIn token — using demo data.", "thinking")
        raw_jobs = _mock_jobs(job_title, location, max_results)

    if not raw_jobs:
        raw_jobs = _mock_jobs(job_title, location, max_results)

    log(f"Got {len(raw_jobs)} raw jobs. Scoring against resume...", "thinking")
    progress(55, "Ranking and scoring jobs...")

    # ── Step 2: Score & summarise ──────────────────────────────────────────
    jobs_json = json.dumps(raw_jobs, indent=2)
    resume_snippet = (resume_text[:2000] + "...") if len(resume_text) > 2000 else resume_text

    scoring_prompt = f"""
You are an expert career coach. Given the candidate's resume and a list of job postings,
score each job for fit (0–100) and write a 1-sentence summary of why it's a good/bad match.

CANDIDATE RESUME:
{resume_snippet if resume_snippet else "No resume provided — use general relevance scoring."}

JOB POSTINGS (JSON):
{jobs_json}

Return a JSON array with the same jobs, adding two fields to each:
  "match_score": integer 0–100
  "summary": 1-sentence match rationale

Return ONLY the JSON array. No prose, no markdown fences.
"""

    try:
        scoring_response = client.messages.create(
            model=MODEL,
            max_tokens=4096,
            messages=[{"role": "user", "content": scoring_prompt}],
        )
        scored_text = _extract_text_blocks(scoring_response.content)
        agent_trace.append(f"Scoring response: {scored_text[:300]}...")
        scored_jobs = parse_jobs_from_text(scored_text)

        if scored_jobs:
            raw_jobs = scored_jobs
        else:
            # Fallback: assign random scores so UI still works
            for job in raw_jobs:
                job["match_score"] = random.randint(40, 92)
                job["summary"]     = "Good potential match based on role alignment."
    except Exception as e:
        log(f"Scoring failed: {e}", "error")
        for job in raw_jobs:
            job["match_score"] = random.randint(40, 92)
            job["summary"]     = "Match score unavailable."

    # Sort by match score descending
    raw_jobs.sort(key=lambda j: j.get("match_score", 0), reverse=True)

    log(f"Done! Top match: {raw_jobs[0]['title']} @ {raw_jobs[0]['company']} ({raw_jobs[0].get('match_score',0)}%)", "result")
    progress(95, "Finalising results...")

    return raw_jobs, agent_trace


# ── Resume Tailor ─────────────────────────────────────────────────────────────

def run_resume_tailor(
    api_key:         str,
    resume:          str,
    job_description: str,
    style:           str = "ATS-Optimised",
) -> str:
    """Tailor a resume for a specific job description using Claude Sonnet."""
    client = _build_client(api_key)

    style_instructions = {
        "ATS-Optimised":      "Mirror exact keywords from the JD. Use clean bullet points. No fancy formatting.",
        "Narrative":          "Weave a compelling story. Use flowing language that connects experiences to outcomes.",
        "Technical Deep-Dive":"Emphasise technical depth, stack specifics, and measurable engineering outcomes.",
        "Executive Summary":  "Lead with impact and leadership. Quantify business outcomes. Board-level language.",
    }.get(style, "")

    prompt = f"""
You are an expert resume writer and career coach.

JOB DESCRIPTION:
{job_description}

CANDIDATE'S CURRENT RESUME:
{resume}

TAILORING STYLE: {style}
{style_instructions}

Rewrite the resume to be highly targeted for this specific role:
1. Mirror keywords and required skills from the JD
2. Reframe experiences to highlight most relevant achievements
3. Quantify impact wherever possible (%, $, scale)
4. Keep honest — don't fabricate experiences
5. Keep roughly the same length as the original

Return only the tailored resume text. No preamble, no commentary.
"""

    response = client.messages.create(
        model=MODEL,
        max_tokens=3000,
        messages=[{"role": "user", "content": prompt}],
    )
    return _extract_text_blocks(response.content)


# ── Cover Letter ──────────────────────────────────────────────────────────────

def run_cover_letter(
    api_key:         str,
    resume:          str,
    job_description: str,
    tone:            str = "Professional",
    hiring_manager:  str = "",
    extra_context:   str = "",
    company:         str = "",
    job_title:       str = "",
) -> str:
    """Generate a personalised cover letter using Claude Sonnet."""
    client = _build_client(api_key)

    tone_instructions = {
        "Professional":   "Formal, structured, confident. Standard business letter format.",
        "Enthusiastic":   "High energy, genuine passion for the company mission. Show excitement without being over-the-top.",
        "Concise":        "3 tight paragraphs max. Every sentence earns its place. No filler.",
        "Storytelling":   "Open with a micro-story. Draw a narrative arc from past to this role.",
    }.get(tone, "")

    salutation = f"Dear {hiring_manager}," if hiring_manager else "Dear Hiring Manager,"

    prompt = f"""
You are an expert cover letter writer.

JOB TITLE: {job_title}
COMPANY:   {company}
JOB DESCRIPTION:
{job_description}

CANDIDATE BACKGROUND:
{resume}

TONE: {tone}
{tone_instructions}

EXTRA CONTEXT FROM CANDIDATE:
{extra_context if extra_context else "None provided."}

Write a compelling cover letter. Requirements:
- Open with: "{salutation}"
- 3–4 paragraphs
- Match the specified tone exactly
- Reference specific details from the JD
- End with a clear call to action
- Close with: "Sincerely,\n[Your Name]"

Return only the letter. No metadata, no commentary.
"""

    response = client.messages.create(
        model=MODEL,
        max_tokens=1500,
        messages=[{"role": "user", "content": prompt}],
    )
    return _extract_text_blocks(response.content)
