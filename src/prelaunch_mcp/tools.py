"""prelaunch_check tool — the core MCP tool.

Smarter than idea-reality's idea_check:
- LLM-powered intent parsing (if user provides ANTHROPIC_API_KEY or OPENAI_API_KEY)
- Multi-source scanning: GitHub, HN, PyPI, npm, Google/DuckDuckGo, Reddit
- Relevance-aware scoring — separates competition from demand
- Actionable insights instead of 3 static template sentences
"""

from __future__ import annotations

import asyncio
import re
from typing import Literal

from .server import mcp
from .parsing.llm_parser import parse_intent_llm
from .sources.github import search_github_repos
from .sources.hn import search_hn
from .sources.npm import search_npm
from .sources.pypi import search_pypi
from .sources.google_search import search_google
from .sources.reddit import search_reddit
from .scoring.engine import compute_signal


# ---------------------------------------------------------------------------
# Fallback keyword extraction (when no LLM API key is available)
# ---------------------------------------------------------------------------

STOP_WORDS = frozenset({
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "will", "would", "could",
    "should", "may", "might", "can", "to", "of", "in", "for", "on", "with",
    "at", "by", "from", "as", "into", "through", "during", "before", "after",
    "between", "out", "off", "over", "under", "then", "once", "here", "there",
    "when", "where", "why", "how", "all", "both", "each", "few", "more",
    "most", "other", "some", "such", "no", "nor", "not", "only", "own",
    "same", "so", "than", "too", "very", "just", "and", "but", "or", "if",
    "that", "which", "what", "this", "it", "its", "i", "me", "my", "we",
    "our", "you", "your", "they", "them", "their", "up", "about", "like",
})

FILLER_WORDS = frozenset({
    "build", "make", "create", "using", "use", "thing", "something",
    "powered", "based", "driven", "enabled", "smart", "intelligent",
    "automatic", "automated", "simple", "easy", "better", "best",
    "good", "great", "modern", "fast", "lightweight", "new",
})


def _fallback_extract_queries(idea_text: str) -> list[str]:
    """Simple keyword extraction when no LLM is available."""
    lowered = idea_text.lower().replace("-", " ")
    cleaned = re.sub(r"[^a-zA-Z0-9\s]", " ", lowered)
    tokens = [w for w in cleaned.split() if len(w) > 1]

    # Remove stop words and filler, keep meaningful terms
    meaningful = [
        w for w in tokens
        if w not in STOP_WORDS and w not in FILLER_WORDS
    ]

    if not meaningful:
        meaningful = [w for w in tokens if w not in STOP_WORDS]
    if not meaningful:
        return [idea_text.strip()[:80]] * 3

    # Generate query variants
    queries = []
    # Full query (up to 5 words)
    queries.append(" ".join(meaningful[:5]))
    # First 3 words
    if len(meaningful) >= 3:
        queries.append(" ".join(meaningful[:3]))
    # First 2 words
    if len(meaningful) >= 2:
        queries.append(" ".join(meaningful[:2]))
    # With "tool" or "software" appended
    queries.append(f"{' '.join(meaningful[:3])} tool")
    queries.append(f"{' '.join(meaningful[:3])} software")

    # Deduplicate
    seen = set()
    unique = []
    for q in queries:
        if q not in seen:
            seen.add(q)
            unique.append(q)

    while len(unique) < 3:
        unique.append(unique[0])

    return unique[:8]


# ---------------------------------------------------------------------------
# Main MCP tool
# ---------------------------------------------------------------------------

@mcp.tool()
async def prelaunch_check(
    idea_text: str,
    depth: Literal["quick", "standard", "deep"] = "standard",
) -> dict:
    """Check if a product idea already exists before building it.

    A smarter pre-build reality check that uses LLM-powered intent parsing
    (when API key is available) and multi-source scanning.

    Uses:
    - Discuss new project ideas
    - Check competition
    - Validate market demand
    - Find if something has been built before

    Environment variables (user provides their own):
    - ANTHROPIC_API_KEY or OPENAI_API_KEY — for LLM-powered intent parsing (optional but recommended)
    - GITHUB_TOKEN — for higher GitHub API rate limits (optional)
    - GOOGLE_CSE_KEY + GOOGLE_CSE_ID — for Google search (optional, DuckDuckGo fallback)

    Args:
        idea_text: Natural-language description of the idea.
        depth:
          - "quick": GitHub + HN only, no LLM (fastest)
          - "standard": All sources in parallel + LLM intent parsing (recommended)
          - "deep": Everything in standard + extra query variants (most thorough)

    Returns:
        Reality check report with competition score, demand score,
        evidence, similar projects, pain signals, and actionable insights.
    """
    # Stage 1: Parse intent
    intent = None
    if depth in ("standard", "deep"):
        intent = await parse_intent_llm(idea_text)

    # Determine search queries
    if intent and intent.has_llm_data:
        queries = intent.search_queries
        parser_used = "llm"
    else:
        queries = _fallback_extract_queries(idea_text)
        parser_used = "fallback"

    # Stage 2: Source scanning
    if depth == "quick":
        # Quick: GitHub + HN only
        github_results, hn_results = await asyncio.gather(
            search_github_repos(queries),
            search_hn(queries),
        )
        result = compute_signal(
            idea_text=idea_text,
            queries=queries,
            intent=intent,
            github_results=github_results,
            hn_results=hn_results,
            depth="quick",
        )
    else:
        # Standard/Deep: all sources in parallel
        search_queries = queries
        if depth == "deep" and intent and intent.has_llm_data:
            # Deep mode: add extra query variants
            extra = [
                f"{intent.category} {intent.target_technology}" if intent.target_technology else "",
                f"{intent.product_type} for {intent.target_audience}" if intent.target_audience else "",
            ]
            search_queries = queries + [q for q in extra if q]

        (
            github_results,
            hn_results,
            npm_results,
            pypi_results,
            google_results,
            reddit_results,
        ) = await asyncio.gather(
            search_github_repos(search_queries),
            search_hn(search_queries),
            search_npm(search_queries),
            search_pypi(search_queries),
            search_google(search_queries),
            search_reddit(search_queries),
        )

        result = compute_signal(
            idea_text=idea_text,
            queries=search_queries,
            intent=intent,
            github_results=github_results,
            hn_results=hn_results,
            npm_results=npm_results,
            pypi_results=pypi_results,
            google_results=google_results,
            reddit_results=reddit_results,
            depth=depth,
        )

    result["meta"]["parser"] = parser_used
    return result
