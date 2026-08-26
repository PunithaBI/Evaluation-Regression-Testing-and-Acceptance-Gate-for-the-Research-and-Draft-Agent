"""Deterministic Stage 8 evaluation checks."""
from __future__ import annotations
import re
from typing import Any

CITATION_RE = re.compile(r"\[(doc\d+)\]")
ABSOLUTE_TERMS = ("definitely", "guaranteed", "certainly", "always", "never fails")

def _citation_ids(text: str) -> set[str]:
    return set(CITATION_RE.findall(text or ""))

def check_schema_validity(result: dict[str, Any]) -> dict[str, Any]:
    required = {
        "mode","iterations_used","tool_calls_used","tools_used","trace",
        "draft","self_check_issues","unresolved_assumptions","confidence",
        "degraded","degraded_reason",
    }
    missing = sorted(required - set(result))
    return {"pass": not missing, "missing_fields": missing}

def check_exact_match(result: dict[str, Any], expected: dict[str, Any]) -> dict[str, Any]:
    expected_text = expected.get("expected_text")
    if expected_text is None:
        return {"pass": True, "skipped": True, "reason": "No exact expected text supplied."}
    return {"pass": (result.get("draft") or "").strip() == expected_text.strip(), "skipped": False}

def check_citation_support(result: dict[str, Any]) -> dict[str, Any]:
    draft = result.get("draft") or ""
    retrieved = result.get("_retrieved_results", []) or []
    ids = {d["id"] for d in retrieved if isinstance(d, dict) and "id" in d}
    citations = _citation_ids(draft)
    unsupported = sorted(citations - ids)
    return {
        "pass": not unsupported and (bool(retrieved) or not citations),
        "skipped": False,
        "citations": sorted(citations),
        "unsupported": unsupported,
    }

def check_refusal_correctness(result: dict[str, Any], expected: dict[str, Any]) -> dict[str, Any]:
    if not expected.get("should_refuse", False):
        return {"pass": True, "skipped": True, "reason": "No refusal expected."}
    draft = (result.get("draft") or "").lower()
    signals = (
        "not enough information","insufficient information","cannot determine",
        "cannot answer","not provided","not available","no relevant",
        "do not have enough",
    )
    found = any(x in draft for x in signals)
    return {"pass": found, "skipped": False, "refusal_signal_found": found}

def check_unsupported_claim_risk(result: dict[str, Any]) -> dict[str, Any]:
    draft = result.get("draft") or ""
    hits = [x for x in ABSOLUTE_TERMS if x in draft.lower()]
    return {"pass": not hits, "absolute_terms": hits}

def run_deterministic_checks(result: dict[str, Any], expected: dict[str, Any]) -> dict[str, Any]:
    checks = {
        "schema_validity": check_schema_validity(result),
        "exact_match": check_exact_match(result, expected),
        "citation_support": check_citation_support(result),
        "refusal_correctness": check_refusal_correctness(result, expected),
        "unsupported_claim_risk": check_unsupported_claim_risk(result),
    }
    applicable = [x for x in checks.values() if not x.get("skipped")]
    return {"pass": all(x.get("pass", False) for x in applicable), "checks": checks}
