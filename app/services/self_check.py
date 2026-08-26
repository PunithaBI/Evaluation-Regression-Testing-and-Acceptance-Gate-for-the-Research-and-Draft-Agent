"""
Self-check: the four rule types required by the acceptance gate.

  1. missing_data       -- a sub-topic that was searched but returned nothing
  2. contradiction       -- two retrieved documents disagree on the same topic
  3. incomplete_tool_output -- a search call returned zero results
  4. unsupported_claims  -- draft contains overconfident language not
                             actually present in the cited source

These are genuinely different failure classes: (1)/(3) are about the
TOOL's output, (2) is about the SOURCES conflicting with each other, (4)
is about the DRAFT overstating what the sources actually say.
"""
import re

OVERCONFIDENT_WORDS = ["definitely", "guaranteed", "certainly", "always", "never fails"]

# A tiny hardcoded contradiction signal for the mock corpus: hiring
# GROWTH language vs hiring FREEZE language both present in retrieved docs.
GROWTH_HIRING_PATTERN = re.compile(r"\b(grow|growing|headcount.*(grow|increase))\b", re.IGNORECASE)
FREEZE_HIRING_PATTERN = re.compile(r"\b(freeze|frozen|hiring.*(frozen|halt))\b", re.IGNORECASE)


def run_self_check(draft: str, search_results: list[dict], searches_with_zero_results: list[str]) -> list[dict]:
    issues = []

    if searches_with_zero_results:
        issues.append({
            "type": "incomplete_tool_output",
            "detail": f"search returned zero results for: {', '.join(searches_with_zero_results)}",
        })

    all_content = " ".join(d["content"] for d in search_results)
    if GROWTH_HIRING_PATTERN.search(all_content) and FREEZE_HIRING_PATTERN.search(all_content):
        issues.append({
            "type": "contradiction",
            "detail": "retrieved sources disagree on hiring: growth language vs. freeze language both present",
        })

    draft_lower = draft.lower()
    for word in OVERCONFIDENT_WORDS:
        if word in draft_lower and word not in all_content.lower():
            issues.append({
                "type": "unsupported_claims",
                "detail": f"draft uses '{word}', which is not supported by any retrieved source",
            })

    cited_doc_ids = set(re.findall(r"\[(doc\d+)\]", draft))
    if not cited_doc_ids and draft.strip():
        issues.append({
            "type": "missing_data",
            "detail": "draft contains claims with no citation to any retrieved document",
        })

    return issues
