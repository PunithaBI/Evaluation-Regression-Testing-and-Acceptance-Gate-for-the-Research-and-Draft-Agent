"""Run Stage 8 from the Stage 5 project root: python -m stage8.run_eval"""
from __future__ import annotations
import asyncio, json
from datetime import datetime, timezone
from typing import Any
from app.services.agent import run_research
from app.services.document_search import search_documents
from .config import BASELINE_DIR, CASES_FILE, REPORTS_DIR, REGRESSION_TOLERANCE
from .evaluator import run_deterministic_checks
from .judge import JudgeClient
from .regression import compare_baseline

def load_cases():
    cases = json.loads(CASES_FILE.read_text(encoding="utf-8"))
    if len(cases) != 25:
        raise ValueError(f"Expected exactly 25 cases, found {len(cases)}")
    return cases

async def evaluate(case: dict[str,Any], version: str, judge: JudgeClient):
    result = await run_research(case["question"], version)
    try:
        evidence = search_documents(case["question"])
    except Exception:
        evidence = []
    evaluation = dict(result)
    evaluation["_retrieved_results"] = evidence
    deterministic = run_deterministic_checks(evaluation, case)
    # Judge only qualitative/non-deterministic failures, not deliberate tool failures.
    judge_result = {"judge_skipped": True, "reason": "Deterministic result sufficient."}
    if not deterministic["pass"] and case["category"] != "tool_failure":
        try:
            judge_result = await judge.judge(
                case["question"], case["expected_behavior"], result.get("draft",""), evidence
            )
        except Exception as exc:
            judge_result = {"judge_skipped": True, "reason": f"Judge error: {exc}"}
    return {
        "case_id":case["id"], "category":case["category"], "prompt_version":version,
        "question":case["question"], "expected_behavior":case["expected_behavior"],
        "result":{k:result.get(k) for k in (
            "mode","draft","confidence","degraded","degraded_reason",
            "iterations_used","tool_calls_used")},
        "deterministic":deterministic, "judge":judge_result,
    }

async def main_async():
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    BASELINE_DIR.mkdir(parents=True, exist_ok=True)
    cases = load_cases()
    stamp = datetime.now(timezone.utc).isoformat()
    outputs = {}
    for version in ("v1","v2"):
        judge = JudgeClient()
        results = []
        for case in cases:
            print(f"[{version}] {case['id']}")
            results.append(await evaluate(case, version, judge))
        outputs[version] = {"timestamp":stamp,"prompt_version":version,
                            "case_count":len(results),"results":results}
    (REPORTS_DIR/"latest_results.json").write_text(
        json.dumps(outputs,indent=2,ensure_ascii=False),encoding="utf-8")
    baseline_path = BASELINE_DIR/"baseline.json"
    if not baseline_path.exists():
        baseline_path.write_text(json.dumps(outputs,indent=2,ensure_ascii=False),encoding="utf-8")
        comparisons = {"v1":{"baseline_created":True},"v2":{"baseline_created":True}}
        regression = False
    else:
        baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
        comparisons = {
            v:compare_baseline(baseline.get(v,{}),outputs[v],REGRESSION_TOLERANCE)
            for v in ("v1","v2")
        }
        regression = any(x.get("regression",False) for x in comparisons.values())
    report = {
        "generated_at":stamp,"case_count":25,"prompt_versions":["v1","v2"],
        "comparison":comparisons,"overall_status":"FAIL" if regression else "PASS"
    }
    report_path = REPORTS_DIR/"latest_report.json"
    report_path.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
    print(f"\nStage 8 status: {report['overall_status']}")
    print(f"Report: {report_path}")
    print(f"Baseline: {baseline_path}")
    return 1 if regression else 0

def main():
    raise SystemExit(asyncio.run(main_async()))

if __name__ == "__main__":
    main()
