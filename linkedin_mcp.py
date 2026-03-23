"""
LinkedIn MCP Client
Wraps the LinkedIn MCP server for job search, profile fetch, and applications.

LinkedIn MCP server provides tools:
  - linkedin_job_search        : search for jobs
  - linkedin_get_job           : get full job details
  - linkedin_get_profile       : get user profile
  - linkedin_easy_apply        : apply to a job (Easy Apply)
  - linkedin_save_job          : save a job posting

The MCP server URL follows the pattern used in Anthropic's Claude integrations.
Replace MCP_SERVER_URL with your actual LinkedIn MCP endpoint.
"""

import json
import re
from typing import Optional

# LinkedIn MCP server URL — update this to your deployment
LINKEDIN_MCP_URL = "https://linkedin.mcp.claude.com/mcp"   # placeholder


def get_mcp_server_config(access_token: str) -> dict:
    """Return MCP server config block for Anthropic API calls."""
    return {
        "type": "url",
        "url":  LINKEDIN_MCP_URL,
        "name": "linkedin-mcp",
        # Pass OAuth token via headers (adjust header name per your MCP deployment)
        "request_headers": {
            "Authorization": f"Bearer {access_token}"
        },
    }


class LinkedInMCPClient:
    """
    Lightweight wrapper that builds structured tool-call prompts for the agent.
    The actual MCP execution happens inside the Anthropic API call in agent.py.
    This class provides helper methods for building instructions and parsing results.
    """

    def __init__(self, access_token: str):
        self.access_token = access_token
        self.server_config = get_mcp_server_config(access_token)

    def search_jobs_prompt(
        self,
        title: str,
        location: str = "",
        experience: str = "",
        keywords: str = "",
        count: int = 20,
    ) -> str:
        filters = []
        if location:   filters.append(f"location: {location}")
        if experience and experience != "Any":
            filters.append(f"experience level: {experience}")
        if keywords:   filters.append(f"keywords: {keywords}")
        filter_str = ", ".join(filters) if filters else "no additional filters"

        return (
            f"Search LinkedIn for '{title}' jobs. Filters — {filter_str}. "
            f"Return the top {count} results as JSON with fields: "
            "id, title, company, location, posted, url, description, easy_apply (bool)."
        )

    def get_job_prompt(self, job_id: str) -> str:
        return f"Fetch full details for LinkedIn job id {job_id}."

    def apply_prompt(self, job_id: str) -> str:
        return f"Apply to LinkedIn job id {job_id} using Easy Apply."

    def save_prompt(self, job_id: str) -> str:
        return f"Save LinkedIn job id {job_id} to the user's saved jobs."


def parse_jobs_from_text(text: str) -> list[dict]:
    """
    Try to extract a JSON job list from the agent's final text output.
    Falls back to an empty list on any parse error.
    """
    # Look for a JSON array in the text
    match = re.search(r"\[.*\]", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass
    return []
