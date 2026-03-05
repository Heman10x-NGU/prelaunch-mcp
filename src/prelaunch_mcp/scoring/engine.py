"""Scoring engine — improved version with relevance-aware scoring.

Key improvements over idea-reality-mcp:
1. Uses LLM-parsed intent for smarter query generation
2. Distinguishes direct competitors from ecosystem noise
3. Incorporates demand signals from Reddit
4. Produces actionable gap analysis, not static templates
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from ..parsing.llm_parser import IdeaIntent
from ..sources.github import GitHubResults
from ..sources.hn import HNResults
from ..sources.npm import NpmResults
from ..sources.pypi import PyPIResults
from ..sources.google_search import GoogleResults
from ..sources.reddit import RedditResults


# ---------------------------------------------------------------------------
# Score functions — same bucket approach but with better caps
# ---------------------------------------------------------------------------

def _github_score(results: GitHubResults) -> dict:
    """Score GitHub presence with separate dimensions."""
    repo_count = results.total_repo_count
    stars = results.max_stars

    # Repo count score — capped more reasonably
    if repo_count == 0:
        repo_score = 0
    elif repo_count <= 5:
        repo_score = 15
    elif repo_count <= 20:
        repo_score = 30
    elif repo_count <= 50:
        repo_score = 45
    elif repo_count <= 100:
        repo_score = 60
    elif repo_count <= 500:
        repo_score = 75
    else:
        repo_score = 85  # Capped at 85, not 90

    # Star score
    if stars < 10:
        star_score = 0
    elif stars <= 100:
        star_score = 20
    elif stars <= 500:
        star_score = 40
    elif stars <= 2000:
        star_score = 60
    elif stars <= 10000:
        star_score = 75
    else:
        star_score = 85

    return {"repo_score": repo_score, "star_score": star_score}


def _hn_score(mentions: int) -> int:
    if mentions == 0:
        return 0
    if mentions <= 3:
        return 15
    if mentions <= 10:
        return 35
    if mentions <= 25:
        return 55
    if mentions <= 50:
        return 70
    return 85


def _pypi_score(count: int) -> int:
    if count == 0:
        return 0
    if count <= 3:
        return 15
    if count <= 10:
        return 35
    if count <= 30:
        return 55
    return 75


def _npm_score(count: int) -> int:
    """npm score — heavily capped because npm search returns noise."""
    if count == 0:
        return 0
    if count <= 5:
        return 10
    if count <= 20:
        return 25
    if count <= 100:
        return 40
    # Anything above 100 is likely noise from npm's broad search
    return 50  # CAPPED at 50, not 90 like idea-reality


def _google_score(total: int) -> int:
    if total == 0:
        return 0
    if total <= 100:
        return 10
    if total <= 1000:
        return 25
    if total <= 10000:
        return 45
    if total <= 100000:
        return 65
    return 80


def _reddit_score(results: RedditResults) -> dict:
    """Score Reddit presence with demand signal detection."""
    mention_score = 0
    if results.total_mentions == 0:
        mention_score = 0
    elif results.total_mentions <= 3:
        mention_score = 15
    elif results.total_mentions <= 10:
        mention_score = 35
    elif results.total_mentions <= 25:
        mention_score = 55
    else:
        mention_score = 70

    # Pain signals are POSITIVE — they mean demand exists
    demand_score = 0
    if results.pain_signals >= 5:
        demand_score = 80
    elif results.pain_signals >= 3:
        demand_score = 60
    elif results.pain_signals >= 1:
        demand_score = 40

    return {"mention_score": mention_score, "demand_score": demand_score}


def _competition_level(signal: int) -> Literal["low", "medium", "high", "very_high"]:
    if signal < 20:
        return "low"
    if signal <= 40:
        return "medium"
    if signal <= 65:
        return "high"
    return "very_high"


# ---------------------------------------------------------------------------
# Pivot hints — much richer than idea-reality's 3 static templates
# ---------------------------------------------------------------------------

def _generate_insights(
    competition_score: int,
    demand_score: int,
    intent: IdeaIntent | None,
    github: GitHubResults,
    reddit: RedditResults | None,
) -> list[str]:
    """Generate actionable insights based on all signals."""
    hints: list[str] = []

    # Competition analysis
    if competition_score >= 65:
        if github.top_repos:
            top = github.top_repos[0]
            hints.append(
                f"🔴 High competition. Top existing project: {top['name']} "
                f"({top['stars']:,} stars). Study its issues for unmet needs."
            )
        else:
            hints.append("🔴 High competition detected across sources.")

        if intent and intent.target_technology:
            hints.append(
                f"💡 Consider: {intent.target_technology}-specific niche. "
                f"Generic solutions exist but specialized ones often don't."
            )
    elif competition_score >= 35:
        hints.append(
            "🟡 Moderate competition — the space exists but isn't saturated. "
            "Focus on a specific workflow or audience segment."
        )
    else:
        hints.append(
            "🟢 Low competition — either a greenfield opportunity or a sign "
            "the market hasn't validated demand yet."
        )

    # Demand analysis
    if reddit and reddit.pain_signals >= 3:
        hints.append(
            f"🔥 Strong demand signal: {reddit.pain_signals} Reddit posts expressing "
            f"unmet need. People are actively looking for this."
        )
    elif reddit and reddit.pain_signals >= 1:
        hints.append(
            f"📊 Some demand signal: {reddit.pain_signals} Reddit post(s) showing interest. "
            "Worth validating with direct user interviews."
        )
    elif reddit and reddit.total_mentions == 0:
        hints.append(
            "⚠️ No Reddit discussions found. Either the market doesn't know it needs "
            "this, or you're using different terminology than users."
        )

    # Gap analysis
    if competition_score >= 35 and demand_score >= 30:
        hints.append(
            "✅ Promising signal: competition exists (validates market) AND "
            "demand signals detected (confirms unmet needs). Focus on differentiation."
        )
    elif competition_score < 20 and demand_score >= 30:
        hints.append(
            "🎯 Best case: low competition but real demand. Move fast — "
            "this window won't stay open long."
        )
    elif competition_score >= 50 and demand_score < 15:
        hints.append(
            "⚠️ Solutions exist but no one seems unhappy with them. The problem "
            "may already be well-solved. Look for an underserved niche."
        )

    # Analogy-based insight
    if intent and intent.analogy:
        hints.append(
            f"🧭 Analogy: \"{intent.analogy}\" — if the reference product is successful, "
            f"validate that the same dynamics apply to {intent.category}."
        )

    return hints[:5]


# ---------------------------------------------------------------------------
# Main compute function
# ---------------------------------------------------------------------------

# Weights for competition score
WEIGHTS = {
    "github_repo": 0.20,
    "github_star": 0.10,
    "hn": 0.15,
    "npm": 0.10,  # Reduced from idea-reality's 0.20
    "pypi": 0.10,
    "google": 0.20,  # NEW — real web presence
    "reddit": 0.15,  # NEW — community signal
}


def compute_signal(
    idea_text: str,
    queries: list[str],
    intent: IdeaIntent | None,
    github_results: GitHubResults,
    hn_results: HNResults,
    *,
    npm_results: NpmResults | None = None,
    pypi_results: PyPIResults | None = None,
    google_results: GoogleResults | None = None,
    reddit_results: RedditResults | None = None,
    depth: str = "standard",
) -> dict:
    """Compute the full reality check output with improved scoring."""

    # Individual scores
    gh_scores = _github_score(github_results)
    hn = _hn_score(hn_results.total_mentions)

    sources_used = ["github", "hackernews"]

    npm_val = 0
    pypi_val = 0
    google_val = 0
    reddit_vals = {"mention_score": 0, "demand_score": 0}

    if npm_results:
        npm_val = _npm_score(npm_results.total_count)
        sources_used.append("npm")
    if pypi_results:
        pypi_val = _pypi_score(pypi_results.total_count)
        sources_used.append("pypi")
    if google_results and not google_results.skipped:
        google_val = _google_score(google_results.total_results)
        sources_used.append("google" if not google_results.skipped else "duckduckgo")
    if reddit_results and not reddit_results.skipped:
        reddit_vals = _reddit_score(reddit_results)
        sources_used.append("reddit")

    # Weighted competition score
    competition_score = int(
        gh_scores["repo_score"] * WEIGHTS["github_repo"]
        + gh_scores["star_score"] * WEIGHTS["github_star"]
        + hn * WEIGHTS["hn"]
        + npm_val * WEIGHTS["npm"]
        + pypi_val * WEIGHTS["pypi"]
        + google_val * WEIGHTS["google"]
        + reddit_vals["mention_score"] * WEIGHTS["reddit"]
    )
    competition_score = max(0, min(100, competition_score))

    # Demand score (separate from competition — this is NEW)
    demand_score = reddit_vals.get("demand_score", 0)

    # Build evidence
    evidence = [
        {
            "source": "github",
            "type": "repo_count",
            "query": queries[0] if queries else "",
            "count": github_results.total_repo_count,
            "detail": f"{github_results.total_repo_count} repos found",
        },
        {
            "source": "github",
            "type": "max_stars",
            "query": queries[0] if queries else "",
            "count": github_results.max_stars,
            "detail": f"Top repo has {github_results.max_stars:,} stars",
        },
    ]
    evidence.extend(hn_results.evidence)
    if npm_results:
        evidence.extend(npm_results.evidence)
    if pypi_results:
        evidence.extend(pypi_results.evidence)
    if google_results:
        evidence.extend(google_results.evidence)
    if reddit_results:
        evidence.extend(reddit_results.evidence)

    # Top competitors/similar projects
    top_similars = list(github_results.top_repos[:5])
    if google_results:
        for r in google_results.top_results[:5]:
            top_similars.append({
                "name": r.get("title", "")[:80],
                "url": r.get("url", ""),
                "stars": 0,
                "updated": "",
                "description": r.get("snippet", "")[:200],
                "source": "web",
            })
    if npm_results:
        for pkg in npm_results.top_packages[:3]:
            top_similars.append({
                "name": f"npm:{pkg['name']}",
                "url": pkg["url"],
                "stars": 0,
                "updated": "",
                "description": pkg["description"][:200],
                "source": "npm",
            })

    # Pain signals from Reddit
    pain_signals = []
    if reddit_results:
        for post in reddit_results.top_posts[:5]:
            if post.get("is_pain_signal"):
                pain_signals.append({
                    "title": post["title"],
                    "url": post["url"],
                    "subreddit": post["subreddit"],
                    "score": post["score"],
                })

    # Generate insights
    insights = _generate_insights(
        competition_score,
        demand_score,
        intent,
        github_results,
        reddit_results,
    )

    # Intent summary (if LLM was used)
    intent_summary = None
    if intent and intent.has_llm_data:
        intent_summary = {
            "category": intent.category,
            "product_type": intent.product_type,
            "target_audience": intent.target_audience,
            "target_technology": intent.target_technology,
            "analogy": intent.analogy,
            "core_problem": intent.core_problem,
        }

    return {
        "competition_score": competition_score,
        "demand_score": demand_score,
        "competition_level": _competition_level(competition_score),
        "intent": intent_summary,
        "evidence": evidence,
        "top_similars": top_similars[:10],
        "pain_signals": pain_signals,
        "insights": insights,
        "meta": {
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "sources_used": sources_used,
            "depth": depth,
            "version": "1.0.0",
            "parser": "llm" if (intent and intent.has_llm_data) else "fallback",
        },
    }
