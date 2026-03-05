"""Smoke tests for prelaunch-mcp."""

import pytest
from prelaunch_mcp.tools import _fallback_extract_queries


class TestFallbackExtraction:
    """Test the fallback keyword extraction (no LLM mode)."""

    def test_returns_at_least_three_queries(self):
        result = _fallback_extract_queries("AI agent security scanner")
        assert len(result) >= 3
        assert all(isinstance(q, str) for q in result)

    def test_returns_at_most_eight_queries(self):
        result = _fallback_extract_queries(
            "AI monitoring observability tracing evaluation pipeline agent security"
        )
        assert len(result) <= 8

    def test_removes_stop_words(self):
        result = _fallback_extract_queries("a tool for the best code review")
        for q in result:
            words = q.split()
            assert "the" not in words
            assert "for" not in words

    def test_removes_filler_words(self):
        result = _fallback_extract_queries("build a smart automated platform")
        for q in result:
            words = q.split()
            assert "build" not in words
            assert "smart" not in words

    def test_short_input(self):
        result = _fallback_extract_queries("redis")
        assert len(result) >= 3

    def test_empty_after_filtering(self):
        result = _fallback_extract_queries("the a is")
        assert len(result) >= 3

    def test_preserves_meaningful_words(self):
        result = _fallback_extract_queries("kubernetes cost optimization dashboard")
        all_text = " ".join(result)
        assert "kubernetes" in all_text
        assert "cost" in all_text


class TestIdeaIntent:
    """Test the IdeaIntent data model."""

    def test_has_llm_data_true(self):
        from prelaunch_mcp.parsing.llm_parser import IdeaIntent
        intent = IdeaIntent(
            original_text="test",
            category="security",
            search_queries=["q1", "q2"],
        )
        assert intent.has_llm_data is True

    def test_has_llm_data_false(self):
        from prelaunch_mcp.parsing.llm_parser import IdeaIntent
        intent = IdeaIntent(original_text="test")
        assert intent.has_llm_data is False


class TestScoringEngine:
    """Test scoring functions."""

    def test_competition_level_low(self):
        from prelaunch_mcp.scoring.engine import _competition_level
        assert _competition_level(10) == "low"

    def test_competition_level_medium(self):
        from prelaunch_mcp.scoring.engine import _competition_level
        assert _competition_level(30) == "medium"

    def test_competition_level_high(self):
        from prelaunch_mcp.scoring.engine import _competition_level
        assert _competition_level(50) == "high"

    def test_competition_level_very_high(self):
        from prelaunch_mcp.scoring.engine import _competition_level
        assert _competition_level(80) == "very_high"

    def test_npm_score_capped(self):
        from prelaunch_mcp.scoring.engine import _npm_score
        # npm score should never exceed 50 — capped to avoid noise from broad npm search
        assert _npm_score(1000000) == 50
        assert _npm_score(500) == 50

    def test_github_score_capped(self):
        from prelaunch_mcp.scoring.engine import _github_score
        scores = _github_score(
            type("GH", (), {"total_repo_count": 100000, "max_stars": 500000, "top_repos": []})()
        )
        assert scores["repo_score"] <= 85
        assert scores["star_score"] <= 85
