"""LLM-powered intent parser — the core intelligence upgrade.

Uses Claude Haiku (or any OpenAI-compatible model) to extract structured
intent from natural language idea descriptions. This replaces the dictionary-
based keyword extraction from idea-reality-mcp.

User provides their own API key via environment variables:
    ANTHROPIC_API_KEY  — for Claude (preferred)
    OPENAI_API_KEY     — for OpenAI-compatible models
    OPENAI_BASE_URL    — for local models (e.g., Ollama, LM Studio)
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field

import httpx


@dataclass
class IdeaIntent:
    """Structured intent extracted from an idea description."""

    original_text: str
    category: str = ""           # e.g., "security", "analytics", "automation"
    product_type: str = ""       # e.g., "CLI tool", "SaaS platform", "API service"
    target_audience: str = ""    # e.g., "AI engineers", "startups", "enterprise"
    target_technology: str = ""  # e.g., "LangChain", "CrewAI", "Kubernetes"
    analogy: str = ""            # e.g., "npm audit but for AI agents"
    core_problem: str = ""       # what problem does this solve
    search_queries: list[str] = field(default_factory=list)  # optimised queries

    @property
    def has_llm_data(self) -> bool:
        return bool(self.category and self.search_queries)


SYSTEM_PROMPT = """You are an expert startup analyst extracting structured intent from product ideas.

Given an idea description, return a JSON object with these fields:
- category: The primary domain (e.g., "security", "developer-tools", "fintech", "healthcare", "analytics", "automation", "infrastructure")
- product_type: What form does this take (e.g., "CLI tool", "SaaS platform", "API service", "open-source library", "browser extension", "mobile app")
- target_audience: Who is this for (e.g., "AI engineers", "startup founders", "enterprise DevOps teams", "frontend developers")
- target_technology: Specific tech stack if mentioned (e.g., "LangChain", "Kubernetes", "React", "PostgreSQL")
- analogy: If the user draws an analogy, capture it (e.g., "npm audit but for AI agents"). Empty string if none.
- core_problem: One sentence about what problem this solves
- search_queries: Array of 5-8 search queries to find existing competitors/similar products. Make these SPECIFIC to the actual product, not the broad ecosystem. Bad: "langchain cli" (finds langchain itself). Good: "AI agent security scanner", "LLM deployment audit tool". Include:
  - 2 queries for GitHub repos
  - 2 queries for companies/products (include "tool", "platform", "product" etc.)
  - 1-2 queries for the specific niche (very targeted)
  - 1 query for the analogy if present

CRITICAL: search_queries must find COMPETITORS, not the underlying technology. If someone says "security scanner for React apps", search for "react security scanner" NOT "react framework".

Return ONLY valid JSON, no markdown, no extra text."""


async def parse_intent_llm(idea_text: str) -> IdeaIntent | None:
    """Extract structured intent using an LLM.

    Tries Anthropic first, then OpenAI-compatible models.
    Returns None if no API key is available or the call fails.
    """
    anthropic_key = os.environ.get("ANTHROPIC_API_KEY")
    openai_key = os.environ.get("OPENAI_API_KEY")

    if anthropic_key:
        return await _parse_anthropic(idea_text, anthropic_key)
    elif openai_key:
        base_url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
        model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
        return await _parse_openai_compatible(idea_text, openai_key, base_url, model)

    return None


async def _parse_anthropic(idea_text: str, api_key: str) -> IdeaIntent | None:
    """Use Anthropic Claude Haiku for parsing."""
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": "claude-haiku-4-5-20251001",
                    "max_tokens": 1024,
                    "system": SYSTEM_PROMPT,
                    "messages": [
                        {"role": "user", "content": f"Extract intent from this product idea:\n\n{idea_text}"}
                    ],
                },
            )
            resp.raise_for_status()
            data = resp.json()
            text = data["content"][0]["text"]
            return _parse_json_response(idea_text, text)
    except (httpx.HTTPError, KeyError, IndexError, json.JSONDecodeError):
        return None


async def _parse_openai_compatible(
    idea_text: str,
    api_key: str,
    base_url: str,
    model: str,
) -> IdeaIntent | None:
    """Use OpenAI-compatible API (works with OpenAI, Ollama, LM Studio, etc.)."""
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{base_url.rstrip('/')}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model,
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": f"Extract intent from this product idea:\n\n{idea_text}"},
                    ],
                    "max_tokens": 1024,
                    "temperature": 0.1,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            text = data["choices"][0]["message"]["content"]
            return _parse_json_response(idea_text, text)
    except (httpx.HTTPError, KeyError, IndexError, json.JSONDecodeError):
        return None


def _parse_json_response(idea_text: str, raw_text: str) -> IdeaIntent | None:
    """Parse LLM JSON response into IdeaIntent."""
    try:
        # Strip markdown code fences if present
        clean = raw_text.strip()
        if clean.startswith("```"):
            clean = re.sub(r"^```(?:json)?\s*\n?", "", clean)
            clean = re.sub(r"\n?```\s*$", "", clean)

        parsed = json.loads(clean)

        queries = parsed.get("search_queries", [])
        if not isinstance(queries, list) or len(queries) < 2:
            return None

        return IdeaIntent(
            original_text=idea_text,
            category=str(parsed.get("category", "")),
            product_type=str(parsed.get("product_type", "")),
            target_audience=str(parsed.get("target_audience", "")),
            target_technology=str(parsed.get("target_technology", "")),
            analogy=str(parsed.get("analogy", "")),
            core_problem=str(parsed.get("core_problem", "")),
            search_queries=[str(q).strip() for q in queries if str(q).strip()][:8],
        )
    except (json.JSONDecodeError, TypeError, ValueError):
        return None
