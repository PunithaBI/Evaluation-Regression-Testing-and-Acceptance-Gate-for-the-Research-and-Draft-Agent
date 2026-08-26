# Research-and-Draft Agent — Stage 5

A bounded ReAct/plan-and-execute agent: gathers facts from a mock local
document corpus, drafts a cited brief, self-checks for four distinct
failure types, and degrades gracefully instead of crashing or looping
forever when a tool fails.

## Real business process vs. the curriculum lab (gap flagged)

The lab says "gathers facts from provided local documents" — it doesn't
address **tool failure mid-research**, which is a real and common
production scenario (a document store times out, a search backend errors).
This project adds explicit forced-failure handling: a genuine exception
from the search tool is caught, logged as an unresolved assumption, and
the agent degrades gracefully with a reduced confidence score rather than
crashing or hanging.

## Architecture

```
POST /research {"question": "..."}
        |
        v
planning.py   -- needs_plan()? >=3 sub-questions -> plan_and_execute
        |                      else -> react
        v
agent.py       -- BOUNDED loop: max_iterations=6, max_tool_calls=4,
        |          timeout=5s -- checked on every step, never unbounded
        v
document_search.py -- the one tool; TF-IDF search over mock corpus;
        |               deliberate forced-failure trigger for testing
        v
drafting.py    -- builds a CITED draft ([docN] markers per claim)
        v
self_check.py  -- 4 rule types: missing_data, contradiction,
        |          incomplete_tool_output, unsupported_claims
        v
confidence computed, degraded flag set if budget exhausted or tool failed,
final answer returned with tools_used + unresolved_assumptions + confidence
```

## Setup
```bash
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8002
```
Windows: `setup.bat`, then `start_server.bat`.

## Tests
```bash
pytest tests/ -v --cov=app --cov-report=term-missing
```
26 tests, 93% coverage.

## Run it
```
start_server.bat       (Terminal 1)
python demo.py          (Terminal 2 -- 5 automated proofs)
python try_it.py         (interactive)
```

## Acceptance gate mapping

| Requirement | Where | Test |
|---|---|---|
| Agents cannot run unbounded loops | `agent.py` (`MAX_ITERATIONS`, `MAX_TOOL_CALLS`, `asyncio.wait_for`) | `test_bounded_iterations_never_exceeded`, `test_bounded_tool_calls_never_exceeded` |
| Every final answer records tools used, unresolved assumptions, confidence | `agent.py` return dict | `test_final_answer_records_tools_used_and_confidence` |
| Graceful degradation tested with one forced tool failure | `document_search.py` (`force_search_failure` trigger) | `test_forced_tool_failure_degrades_gracefully_not_a_crash` |

## Bugs found and fixed while testing

1. **Decimal-number truncation**: the first draft split sentences on every
   `"."`, which broke `"4.2 million"` into `"4."` — caught immediately by
   the first live smoke test. Fixed with a regex that only splits on
   `". "` following a lowercase letter, not mid-number.

## Known limitations

- TF-IDF over a small 5-document mock corpus means even genuinely
  unrelated queries can weakly exceed the relevance floor and retrieve
  something — a real embedding model over a larger corpus would separate
  relevant/irrelevant content more cleanly. Observed directly while
  building the demo: a deliberately unrelated "no-match" test query still
  triggered a (valid) contradiction finding rather than a clean
  zero-results case, even though `incomplete_tool_output` is separately
  proven correct by its own unit test.
- Contradiction detection is a single hardcoded topic pattern (hiring
  growth vs. freeze), not general-purpose contradiction detection.
- No authentication — out of scope for this stage.
