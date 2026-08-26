"""
Proves draft citations are correct and decimal numbers aren't broken.

draft_from_results() is now async (it calls a real LLM when
OPENROUTER_API_KEY is configured). These tests deliberately run with no
API key set, so they exercise the deterministic template fallback --
keeping this test file fast, free, and network-independent, exactly as
before the LLM rebuild.
"""
import pytest

from app.services.drafting import draft_from_results, get_prompt_versions


@pytest.fixture(autouse=True)
def _no_api_key(monkeypatch):
    # Force the offline template fallback path for these unit tests --
    # LLM-backed behavior is covered separately by Stage 8's evaluation
    # harness against a live/mocked provider.
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)


@pytest.mark.asyncio
async def test_no_results_produces_empty_draft():
    assert await draft_from_results("q", []) == ""


@pytest.mark.asyncio
async def test_draft_includes_citation_markers():
    results = [{"id": "doc1", "content": "Revenue grew.", "score": 0.9}]
    draft = await draft_from_results("q", results)
    assert "[doc1]" in draft


@pytest.mark.asyncio
async def test_decimal_numbers_not_truncated():
    results = [{"id": "doc1", "content": "Revenue reached 4.2 million dollars this quarter.", "score": 0.9}]
    draft = await draft_from_results("q", results)
    assert "4.2 million" in draft


def test_two_prompt_versions_exist_and_differ():
    versions = get_prompt_versions()
    assert set(versions) == {"v1", "v2"}
    assert versions["v1"] != versions["v2"]
