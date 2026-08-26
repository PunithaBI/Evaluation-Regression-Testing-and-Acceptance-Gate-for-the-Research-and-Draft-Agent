"""Baseline/current regression comparison."""
from typing import Any

def compare_baseline(baseline: dict[str, Any], current: dict[str, Any],
                     tolerance: float = 0.0) -> dict[str, Any]:
    old = {x["case_id"]: x for x in baseline.get("results", [])}
    new = {x["case_id"]: x for x in current.get("results", [])}
    regressions, improvements = [], []
    for cid, cur in new.items():
        if cid not in old:
            continue
        op = old[cid].get("deterministic", {}).get("pass", False)
        cp = cur.get("deterministic", {}).get("pass", False)
        if op and not cp:
            regressions.append(cid)
        elif not op and cp:
            improvements.append(cid)
    old_rate = sum(x.get("deterministic",{}).get("pass",False) for x in old.values()) / max(1,len(old))
    new_rate = sum(x.get("deterministic",{}).get("pass",False) for x in new.values()) / max(1,len(new))
    rate_regression = new_rate < old_rate - tolerance
    return {
        "regressions": regressions,
        "improvements": improvements,
        "baseline_pass_rate": round(old_rate,4),
        "current_pass_rate": round(new_rate,4),
        "pass_rate_change": round(new_rate-old_rate,4),
        "regression": bool(regressions or rate_regression),
    }
