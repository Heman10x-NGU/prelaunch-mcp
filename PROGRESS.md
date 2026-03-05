# Prelaunch MCP — Progress Log

## v1.0.0 — Initial Release (March 2026)

### What's Built

- **Phase 1**: LLM-powered intent parsing (`parsing/llm_parser.py`)
  - Supports Anthropic Claude, OpenAI, and any OpenAI-compatible model (Ollama, LM Studio)
  - Structured `IdeaIntent` extraction: category, product type, target audience, analogy, search queries
  - Fallback keyword extraction when no API key provided
  - Users provide their own API keys via environment variables

- **Phase 2**: Multi-source scanning (6 sources)
  - **GitHub** — repo search with query-hit relevance ranking
  - **Hacker News** — Algolia API, last 12 months
  - **npm** — registry search (scoring capped at 50 to avoid noise)
  - **PyPI** — HTML scraping for package search
  - **Google/DuckDuckGo** — web search for real companies (DDG fallback needs no API key)
  - **Reddit** — pain signal detection across r/SaaS, r/startups, r/selfhosted, etc.

### Test Results

| Idea                      | idea-reality Score | prelaunch Score | prelaunch Demand |
| ------------------------- | ------------------ | --------------- | ---------------- |
| AI agent security scanner | 74/100 (HIGH)      | 38/100 (medium) | 80/100           |

Key improvements:

- idea-reality found LangChain (128K⭐) as "competitor" → prelaunch found `hexstrike-ai` (7K⭐, actual security tool)
- idea-reality gave 3 static sentences → prelaunch found 6 Reddit pain signals showing real demand
- npm noise eliminated (capped at 50 in scoring vs 90)

### What's Next (v1.1)

- [ ] Phase 3: LLM-powered gap analysis (using the scored results)
- [ ] Semantic relevance filtering (filter out irrelevant GitHub results)
- [ ] Crunchbase/YC data source
- [ ] Web UI at `prelaunch.dev`
- [ ] PyPI publication for `pip install prelaunch-mcp`
