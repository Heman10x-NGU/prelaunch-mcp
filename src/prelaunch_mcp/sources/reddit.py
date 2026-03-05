"""Reddit source — detect demand/pain signals from real users."""

from __future__ import annotations

from dataclasses import dataclass, field

import httpx

# Reddit JSON search API — no auth needed for public search
REDDIT_SEARCH_API = "https://www.reddit.com/search.json"

# Subreddits with the highest signal for startup/product ideas
SIGNAL_SUBREDDITS = [
    "SaaS", "startups", "selfhosted", "DevOps", "MachineLearning",
    "artificial", "langchain", "LocalLLaMA",
]

# Pain signal keywords that indicate unmet demand
PAIN_KEYWORDS = [
    "looking for", "anyone built", "frustrated with", "is there a",
    "wish there was", "need a tool", "alternative to", "better than",
    "struggling with", "how do you handle", "any recommendations",
]


@dataclass
class RedditResults:
    """Aggregated Reddit search results."""

    total_mentions: int = 0
    pain_signals: int = 0  # posts expressing unmet demand
    top_posts: list[dict] = field(default_factory=list)
    evidence: list[dict] = field(default_factory=list)
    skipped: bool = False


async def search_reddit(queries: list[str]) -> RedditResults:
    """Search Reddit for discussions and pain signals about the idea.

    Uses the public Reddit JSON API (no auth required).
    """
    total_mentions = 0
    pain_count = 0
    all_posts: list[dict] = []
    evidence: list[dict] = []

    headers = {
        "User-Agent": "prelaunch-mcp/1.0 (idea validation tool)",
    }

    async with httpx.AsyncClient(timeout=10.0) as client:
        for query in queries[:4]:
            try:
                resp = await client.get(
                    REDDIT_SEARCH_API,
                    params={
                        "q": query,
                        "sort": "relevance",
                        "t": "year",  # Last year only
                        "limit": 10,
                        "type": "link",
                    },
                    headers=headers,
                )
                resp.raise_for_status()
                data = resp.json()

                posts = data.get("data", {}).get("children", [])
                count = len(posts)
                total_mentions += count

                evidence.append({
                    "source": "reddit",
                    "type": "mention_count",
                    "query": query,
                    "count": count,
                    "detail": f"{count} Reddit posts in last 12 months for '{query}'",
                })

                for post_wrapper in posts:
                    post = post_wrapper.get("data", {})
                    title = post.get("title", "")
                    selftext = post.get("selftext", "")[:200]
                    subreddit = post.get("subreddit", "")
                    score = post.get("score", 0)
                    num_comments = post.get("num_comments", 0)
                    url = f"https://reddit.com{post.get('permalink', '')}"

                    # Check for pain signals
                    combined_text = f"{title} {selftext}".lower()
                    is_pain = any(kw in combined_text for kw in PAIN_KEYWORDS)
                    if is_pain:
                        pain_count += 1

                    all_posts.append({
                        "title": title[:150],
                        "url": url,
                        "subreddit": subreddit,
                        "score": score,
                        "comments": num_comments,
                        "is_pain_signal": is_pain,
                        "snippet": selftext[:150],
                    })

            except httpx.HTTPError:
                evidence.append({
                    "source": "reddit",
                    "type": "error",
                    "query": query,
                    "count": 0,
                    "detail": f"Reddit search failed for '{query}'",
                })

    # Deduplicate by URL, sort by relevance (pain signals first, then score)
    seen: set[str] = set()
    unique: list[dict] = []
    for p in sorted(
        all_posts,
        key=lambda x: (x.get("is_pain_signal", False), x.get("score", 0)),
        reverse=True,
    ):
        if p["url"] not in seen:
            seen.add(p["url"])
            unique.append(p)

    return RedditResults(
        total_mentions=total_mentions,
        pain_signals=pain_count,
        top_posts=unique[:8],
        evidence=evidence,
    )
