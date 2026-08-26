"""Proves all four self-check rule types fire correctly."""
from app.services.self_check import run_self_check


def test_incomplete_tool_output_detected():
    issues = run_self_check("some draft [doc1]", [], ["a query with no results"])
    assert any(i["type"] == "incomplete_tool_output" for i in issues)


def test_contradiction_detected_for_hiring_growth_vs_freeze():
    results = [
        {"id": "doc3", "content": "Engineering plans to grow headcount significantly."},
        {"id": "doc4", "content": "All hiring is frozen due to budget constraints."},
    ]
    issues = run_self_check("draft [doc3] [doc4]", results, [])
    assert any(i["type"] == "contradiction" for i in issues)


def test_unsupported_claims_detected_for_overconfident_language():
    results = [{"id": "doc1", "content": "Revenue grew modestly."}]
    issues = run_self_check("Revenue definitely grew massively [doc1]", results, [])
    assert any(i["type"] == "unsupported_claims" for i in issues)


def test_missing_data_detected_when_draft_has_no_citations():
    issues = run_self_check("Some claim with no citation at all.", [{"id": "doc1", "content": "x"}], [])
    assert any(i["type"] == "missing_data" for i in issues)


def test_clean_draft_with_no_issues():
    results = [{"id": "doc1", "content": "Revenue grew steadily."}]
    issues = run_self_check("Revenue grew [doc1].", results, [])
    assert issues == []
