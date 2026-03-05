# Contributing to prelaunch-mcp

Thanks for your interest in contributing! Here's how to get started.

## Setup

```bash
git clone https://github.com/heman10x/prelaunch-mcp.git
cd prelaunch-mcp
uv sync --dev
```

## Running Tests

```bash
uv run pytest tests/ -v
```

## Adding a New Source

1. Create `src/prelaunch_mcp/sources/your_source.py`
2. Define a `@dataclass` for results (see `reddit.py` for template)
3. Add an async `search_*()` function
4. Wire it into `tools.py` and `scoring/engine.py`
5. Add tests in `tests/`

## Adding LLM Providers

The LLM parser (`parsing/llm_parser.py`) supports any OpenAI-compatible API. To add a new provider:

1. Set `OPENAI_BASE_URL` to the provider's endpoint
2. Set `OPENAI_MODEL` to the model name
3. Set `OPENAI_API_KEY` to your key

## Code Style

- Python 3.11+
- Type hints everywhere
- Async-first (all source connectors are async)
- Keep dependencies minimal
