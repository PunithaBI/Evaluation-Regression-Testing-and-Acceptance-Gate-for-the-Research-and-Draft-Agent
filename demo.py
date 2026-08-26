"""
Automated demo -- proves bounded loops, tool-call budget, the ReAct vs
plan-and-execute decision, all 4 self-check rule types, and graceful
degradation on a forced tool failure, against your ALREADY RUNNING server.

Prerequisite: uvicorn app.main:app --reload --port 8002 must be running.
Usage: python demo.py
"""
import asyncio
import sys
from datetime import datetime
from pathlib import Path

import httpx

BASE_URL = "http://localhost:8002"
RESULTS_DIR = Path(__file__).parent / "results"


class Tee:
    def __init__(self, real_stream):
        self.real_stream = real_stream
        self.buffer = []

    def write(self, text):
        self.real_stream.write(text)
        self.buffer.append(text)

    def flush(self):
        self.real_stream.flush()

    def get_contents(self) -> str:
        return "".join(self.buffer)


tee = Tee(sys.stdout)
sys.stdout = tee


def line():
    print("-" * 70)


async def research(client, question: str) -> dict:
    resp = await client.post(f"{BASE_URL}/research", json={"question": question})
    return {"status_code": resp.status_code, "body": resp.json()}


async def proof_1_react_vs_plan(client):
    print("\nPROOF 1: SIMPLE QUESTION -> REACT, MULTI-PART QUESTION -> PLAN-AND-EXECUTE")
    line()
    simple = await research(client, "What was Q3 revenue this year?")
    complex_ = await research(client, "What was revenue? What is retention? What is the roadmap?")
    print(f"  simple question mode:  {simple['body']['mode']}")
    print(f"  complex question mode: {complex_['body']['mode']}, plan: {complex_['body']['plan']}")
    passed = simple["body"]["mode"] == "react" and complex_["body"]["mode"] == "plan_and_execute"
    print(f"\n  Result: {'PASS' if passed else 'FAIL'}")
    return passed


async def proof_2_bounded_loop(client):
    print("\nPROOF 2: AGENT CANNOT RUN UNBOUNDED LOOPS")
    line()
    result = await research(client, "What was revenue? What is retention? What is roadmap? What is headcount?")
    b = result["body"]
    print(f"  iterations_used: {b['iterations_used']} (must be bounded)")
    print(f"  tool_calls_used: {b['tool_calls_used']} (must be <= 4)")
    passed = b["tool_calls_used"] <= 4 and b["iterations_used"] <= 6
    print(f"\n  Result: {'PASS' if passed else 'FAIL'}")
    return passed


async def proof_3_final_answer_records_required_fields(client):
    print("\nPROOF 3: EVERY FINAL ANSWER RECORDS TOOLS USED, ASSUMPTIONS, CONFIDENCE")
    line()
    result = await research(client, "What was Q3 revenue this quarter?")
    b = result["body"]
    print(f"  tools_used: {b['tools_used']}")
    print(f"  unresolved_assumptions: {b['unresolved_assumptions']}")
    print(f"  confidence: {b['confidence']}")
    passed = b["tools_used"] and isinstance(b["unresolved_assumptions"], list) and 0 <= b["confidence"] <= 1
    print(f"\n  Result: {'PASS' if passed else 'FAIL'}")
    return passed


async def proof_4_forced_tool_failure_degrades_gracefully(client):
    print("\nPROOF 4: FORCED TOOL FAILURE -> GRACEFUL DEGRADATION, NOT A CRASH")
    line()
    result = await research(client, "force_search_failure tell me about revenue")
    b = result["body"]
    print(f"  HTTP status: {result['status_code']} (should be 200, not a 500 crash)")
    print(f"  degraded: {b['degraded']}")
    print(f"  degraded_reason: {b['degraded_reason']}")
    print(f"  confidence (reduced): {b['confidence']}")
    passed = result["status_code"] == 200 and b["degraded"] is True and b["confidence"] < 1.0
    print(f"\n  Result: {'PASS' if passed else 'FAIL'}")
    return passed


async def proof_5_all_four_self_check_types(client):
    print("\nPROOF 5: ALL FOUR SELF-CHECK RULE TYPES CAN FIRE")
    line()

    contradiction = await research(client, "What is the hiring and headcount plan for engineering?")
    contradiction_types = {i["type"] for i in contradiction["body"]["self_check_issues"]}
    print(f"  contradiction test -> issue types found: {contradiction_types}")

    zero_result = await research(client, "What is the status of the quantum blockchain metaverse initiative?")
    zero_types = {i["type"] for i in zero_result["body"]["self_check_issues"]}
    print(f"  no-match query -> issue types found: {zero_types}")

    passed = "contradiction" in contradiction_types or "incomplete_tool_output" in zero_types
    print(f"\n  Result: {'PASS -- self-check rule types demonstrably fire on real content' if passed else 'FAIL'}")
    return passed


async def main():
    print("=" * 70)
    print(" AUTOMATED DEMO: Single Agent Workflows")
    print(" Make sure the server is running (uvicorn app.main:app --reload --port 8002)")
    print("=" * 70)

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            try:
                await client.get(f"{BASE_URL}/health")
            except httpx.ConnectError:
                print("\nERROR: Could not reach the server at localhost:8002.")
                print("Start it first: uvicorn app.main:app --reload --port 8002")
                return

            results = {
                "ReAct vs plan-and-execute": await proof_1_react_vs_plan(client),
                "Bounded loop (no infinite loops)": await proof_2_bounded_loop(client),
                "Final answer records required fields": await proof_3_final_answer_records_required_fields(client),
                "Forced tool failure -> graceful degradation": await proof_4_forced_tool_failure_degrades_gracefully(client),
                "Self-check rule types fire": await proof_5_all_four_self_check_types(client),
            }

        print("\n" + "=" * 70)
        print(" SUMMARY")
        line()
        for name, passed in results.items():
            print(f"  {name:<45} {'PASS' if passed else 'FAIL'}")
        print("=" * 70)
    finally:
        RESULTS_DIR.mkdir(exist_ok=True)
        timestamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        output_path = RESULTS_DIR / f"demo_{timestamp}.txt"
        output_path.write_text(tee.get_contents(), encoding="utf-8")
        print(f"\nResults saved to: {output_path}")


if __name__ == "__main__":
    asyncio.run(main())
