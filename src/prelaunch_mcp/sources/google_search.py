"""Google Custom Search source — finds real companies and products, not just code repos."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

import httpx

GOOGLE_CSE_API = "https://www.googleapis.com/customsearch/v1"

# DuckDuckGo instant answer API as fallback (no auth needed)
DDG_API = "https://api.duckduckgo.com/"


@dataclass
class GoogleResults:
    """Aggregated web search results."""

    total_results: int = 0
    top_results: list[dict] = field(default_factory=list)
    evidence: list[dict] = field(default_factory=list)
    skipped: bool = False


async def search_google(queries: list[str]) -> GoogleResults:
    """Search Google Custom Search or DuckDuckGo for companies/products.

    Requires GOOGLE_CSE_KEY and GOOGLE_CSE_ID environment variables for Google.
    Falls back to DuckDuckGo instant answer API if not set.
    """
    cse_key = os.environ.get("GOOGLE_CSE_KEY")
    cse_id = os.environ.get("GOOGLE_CSE_ID")

    if cse_key and cse_id:
        return await _search_google_cse(queries, cse_key, cse_id)
    else:
        return await _search_duckduckgo(queries)


async def _search_google_cse(
    queries: list[str], api_key: str, cse_id: str
) -> GoogleResults:
    """Use Google Custom Search API."""
    total = 0
    all_results: list[dict] = []
    evidence: list[dict] = []

    async with httpx.AsyncClient(timeout=10.0) as client:
        for query in queries[:3]:  # Google CSE has daily limits, be conservative
            try:
                resp = await client.get(
                    GOOGLE_CSE_API,
                    params={
                        "key": api_key,
                        "cx": cse_id,
                        "q": query,
                        "num": 5,
                    },
                )
                resp.raise_for_status()
                data = resp.json()

                search_info = data.get("searchInformation", {})
                result_count = int(search_info.get("totalResults", 0))
                total += result_count

                evidence.append({
                    "source": "google",
                    "type": "result_count",
                    "query": query,
                    "count": result_count,
                    "detail": f"{result_count} web results for '{query}'",
                })

                for item in data.get("items", []):
                    all_results.append({
                        "title": item.get("title", ""),
                        "url": item.get("link", ""),
                        "snippet": item.get("snippet", ""),
                        "source": "google",
                    })
            except httpx.HTTPError:
                evidence.append({
                    "source": "google",
                    "type": "error",
                    "query": query,
                    "count": 0,
                    "detail": f"Google search failed for '{query}'",
                })

    # Deduplicate by URL
    seen_urls: set[str] = set()
    unique: list[dict] = []
    for r in all_results:
        if r["url"] not in seen_urls:
            seen_urls.add(r["url"])
            unique.append(r)

    return GoogleResults(
        total_results=total,
        top_results=unique[:10],
        evidence=evidence,
    )


async def _search_duckduckgo(queries: list[str]) -> GoogleResults:
    """Use DuckDuckGo instant answer API as fallback (no auth needed)."""
    all_results: list[dict] = []
    evidence: list[dict] = []
    total = 0

    async with httpx.AsyncClient(timeout=10.0) as client:
        for query in queries[:4]:
            try:
                resp = await client.get(
                    DDG_API,
                    params={"q": query, "format": "json", "no_redirect": 1},
                )
                resp.raise_for_status()
                data = resp.json()

                # DuckDuckGo returns related topics and results
                related = data.get("RelatedTopics", [])
                results_list = data.get("Results", [])

                count = len(related) + len(results_list)
                total += count

                evidence.append({
                    "source": "duckduckgo",
                    "type": "result_count",
                    "query": query,
                    "count": count,
                    "detail": f"{count} DuckDuckGo results for '{query}'",
                })

                for item in related[:5]:
                    if isinstance(item, dict) and "FirstURL" in item:
                        all_results.append({
                            "title": item.get("Text", "")[:100],
                            "url": item.get("FirstURL", ""),
                            "snippet": item.get("Text", "")[:200],
                            "source": "duckduckgo",
                        })

                for item in results_list[:3]:
                    if isinstance(item, dict):
                        all_results.append({
                            "title": item.get("Text", "")[:100],
                            "url": item.get("FirstURL", ""),
                            "snippet": item.get("Text", "")[:200],
                            "source": "duckduckgo",
                        })

            except httpx.HTTPError:
                evidence.append({
                    "source": "duckduckgo",
                    "type": "error",
                    "query": query,
                    "count": 0,
                    "detail": f"DuckDuckGo search failed for '{query}'",
                })

    # Deduplicate
    seen: set[str] = set()
    unique: list[dict] = []
    for r in all_results:
        if r["url"] not in seen:
            seen.add(r["url"])
            unique.append(r)

    return GoogleResults(
        total_results=total,
        top_results=unique[:10],
        evidence=evidence,
    )
