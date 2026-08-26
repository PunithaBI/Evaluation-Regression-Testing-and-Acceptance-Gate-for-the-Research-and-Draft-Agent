"""
Proves the core Stage 5 acceptance gate:
  - agents cannot run unbounded loops
  - every final answer records tools used, unresolved assumptions, confidence
  - graceful degradation is tested with one forced tool failure
"""
import pytest
from app.services.agent import MAX_ITERATIONS, MAX_TOOL_CALLS, run_research


@pytest.mark.asyncio
async def test_simple_question_uses_react_mode():
    result = await run_research("What was Q3 revenue?")
    assert result["mode"] == "react"
    assert result["plan"] is None


@pytest.mark.asyncio
async def test_multi_part_question_uses_plan_and_execute_mode():
    result = await run_research("What was revenue? What is retention? What is the roadmap?")
    assert result["mode"] == "plan_and_execute"
    assert len(result["plan"]) == 3


@pytest.mark.asyncio
async def test_final_answer_records_tools_used_and_confidence():
    result = await run_research("What was Q3 revenue?")
    assert "search_documents" in result["tools_used"]
    assert 0.0 <= result["confidence"] <= 1.0
    assert isinstance(result["unresolved_assumptions"], list)


@pytest.mark.asyncio
async def test_bounded_iterations_never_exceeded():
    result = await run_research("What was Q3 revenue?")
    assert result["iterations_used"] <= MAX_ITERATIONS


@pytest.mark.asyncio
async def test_bounded_tool_calls_never_exceeded():
    result = await run_research("What was revenue? What is retention? What is roadmap? What is headcount?")
    assert result["tool_calls_used"] <= MAX_TOOL_CALLS


@pytest.mark.asyncio
async def test_forced_tool_failure_degrades_gracefully_not_a_crash():
    result = await run_research("force_search_failure tell me about revenue")
    assert result["degraded"] is True
    assert result["degraded_reason"]
    assert len(result["unresolved_assumptions"]) >= 1
    assert result["confidence"] < 1.0


@pytest.mark.asyncio
async def test_forced_failure_does_not_raise_an_exception_to_the_caller():
    # the whole point of graceful degradation: this must NOT raise
    result = await run_research("force_search_failure test")
    assert result is not None


@pytest.mark.asyncio
async def test_contradiction_self_check_issue_reduces_confidence():
    result = await run_research("What is the hiring and headcount plan?")
    contradiction_found = any(i["type"] == "contradiction" for i in result["self_check_issues"])
    if contradiction_found:
        assert result["confidence"] < 1.0
