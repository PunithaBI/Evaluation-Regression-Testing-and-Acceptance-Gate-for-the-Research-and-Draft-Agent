"""
The bounded agent loop -- the core of Stage 5.

Two paths:
  - REACT: simple question -> search once, draft, self-check, optionally
    one bounded retry search if issues were found, then finish.
  - PLAN_AND_EXECUTE: question decomposed into >=3 sub-questions ->
    search each sub-question (bounded by max_tool_calls), combine into
    one draft, self-check once, finish.

Both paths are HARD-BOUNDED: max_iterations, max_tool_calls, and a
wall-clock timeout via asyncio.wait_for. If the budget runs out before
finishing, the agent returns whatever partial draft it has, marked
degraded=True with a clear reason -- it NEVER silently loops forever and
NEVER crashes on a tool failure.

LLM note: draft_from_results() is now a real LLM call (see drafting.py)
when OPENROUTER_API_KEY is configured, falling back to a deterministic
template otherwise. Because a live network call no longer completes in
milliseconds, TIMEOUT_SECONDS is configurable via the
AGENT_TIMEOUT_SECONDS env var and defaults higher than the original
template-only budget -- still a hard bound, just a realistic one.
"""
import asyncio
import os

from app.services.document_search import ToolFailureError, search_documents
from app.services.drafting import PromptVersion, draft_from_results
from app.services.planning import decompose, needs_plan
from app.services.self_check import run_self_check

MAX_ITERATIONS = 6
MAX_TOOL_CALLS = 4
TIMEOUT_SECONDS = float(os.getenv("AGENT_TIMEOUT_SECONDS", "20.0"))


class AgentBudgetExceeded(Exception):
    pass


class _RunState:
    def __init__(self):
        self.iterations = 0
        self.tool_calls = 0
        self.tools_used: list[str] = []
        self.trace: list[dict] = []
        self.zero_result_queries: list[str] = []
        self.unresolved_assumptions: list[str] = []

    def note(self, step: str, action: str, observation: str):
        self.trace.append({"step": step, "action": action, "observation": observation})

    def bump_iteration(self):
        self.iterations += 1
        if self.iterations > MAX_ITERATIONS:
            raise AgentBudgetExceeded(f"exceeded max_iterations={MAX_ITERATIONS}")

    def call_tool(self, name: str):
        self.tool_calls += 1
        self.tools_used.append(name)
        if self.tool_calls > MAX_TOOL_CALLS:
            raise AgentBudgetExceeded(f"exceeded max_tool_calls={MAX_TOOL_CALLS}")


def _safe_search(state: _RunState, query: str) -> list[dict]:
    state.call_tool("search_documents")
    try:
        results = search_documents(query)
    except ToolFailureError as exc:
        state.unresolved_assumptions.append(f"tool failure on search('{query[:40]}...'): {exc}")
        state.note("act", f"search_documents({query[:40]!r})", f"FAILED: {exc}")
        return []
    if not results:
        state.zero_result_queries.append(query)
    state.note("act", f"search_documents({query[:40]!r})", f"{len(results)} result(s)")
    return results


async def _run_react(
    state: _RunState, question: str, prompt_version: PromptVersion
) -> tuple[str, list[dict]]:
    state.bump_iteration()
    results = _safe_search(state, question)

    state.bump_iteration()
    draft = await draft_from_results(question, results, prompt_version)
    state.note("think", "draft", f"{len(draft)} chars")

    state.bump_iteration()
    issues = run_self_check(draft, results, state.zero_result_queries)
    state.note("think", "self_check", f"{len(issues)} issue(s)")

    if issues and state.tool_calls < MAX_TOOL_CALLS:
        state.bump_iteration()
        retry_results = _safe_search(state, question + " details")
        if retry_results:
            results = results + [r for r in retry_results if r["id"] not in {x["id"] for x in results}]
            draft = await draft_from_results(question, results, prompt_version)
            issues = run_self_check(draft, results, state.zero_result_queries)

    return draft, issues


async def _run_plan_and_execute(
    state: _RunState, question: str, prompt_version: PromptVersion
) -> tuple[str, list[dict], list[str]]:
    plan = decompose(question)
    all_results: list[dict] = []

    for sub_question in plan:
        if state.tool_calls >= MAX_TOOL_CALLS:
            state.unresolved_assumptions.append(f"budget exhausted before researching: {sub_question}")
            break
        state.bump_iteration()
        results = _safe_search(state, sub_question)
        all_results.extend(r for r in results if r["id"] not in {x["id"] for x in all_results})

    state.bump_iteration()
    draft = await draft_from_results(question, all_results, prompt_version)
    state.note("think", "draft (combined)", f"{len(draft)} chars")

    state.bump_iteration()
    issues = run_self_check(draft, all_results, state.zero_result_queries)
    state.note("think", "self_check", f"{len(issues)} issue(s)")

    return draft, issues, plan


def _compute_confidence(issues: list[dict], degraded: bool) -> float:
    confidence = 1.0
    confidence -= 0.2 * len(issues)
    if degraded:
        confidence -= 0.3
    return round(max(0.1, confidence), 2)


async def run_research(question: str, prompt_version: PromptVersion = "v1") -> dict:
    state = _RunState()
    degraded = False
    degraded_reason = None
    plan = None
    draft = ""
    issues: list[dict] = []

    async def _do_run():
        nonlocal draft, issues, plan
        if needs_plan(question):
            draft, issues, plan = await _run_plan_and_execute(state, question, prompt_version)
        else:
            draft, issues = await _run_react(state, question, prompt_version)

    try:
        await asyncio.wait_for(_do_run(), timeout=TIMEOUT_SECONDS)
    except AgentBudgetExceeded as exc:
        degraded = True
        degraded_reason = str(exc)
    except asyncio.TimeoutError:
        degraded = True
        degraded_reason = f"exceeded timeout_seconds={TIMEOUT_SECONDS}"
    except Exception as exc:
        # LLM/network failures (bad API key, provider error, etc.) must
        # degrade gracefully like any other tool failure -- never crash
        # the run or bubble a raw exception to the endpoint.
        degraded = True
        degraded_reason = f"draft generation failed: {exc}"

    if not draft and state.unresolved_assumptions:
        degraded = True
        degraded_reason = degraded_reason or "no draft could be produced after tool failures"

    confidence = _compute_confidence(issues, degraded)

    return {
        "mode": "plan_and_execute" if plan else "react",
        "plan": plan,
        "iterations_used": state.iterations,
        "tool_calls_used": state.tool_calls,
        "tools_used": state.tools_used,
        "trace": state.trace,
        "draft": draft,
        "self_check_issues": issues,
        "unresolved_assumptions": state.unresolved_assumptions,
        "confidence": confidence,
        "degraded": degraded,
        "degraded_reason": degraded_reason,
    }
