"""Interactive: ask your own research question, see the full agent trace.
Auto-saves session."""
import sys
from datetime import datetime
from pathlib import Path
import httpx

BASE_URL = "http://localhost:8002"
RESULTS_DIR = Path(__file__).parent / "results"


class Tee:
    def __init__(self, s):
        self.s = s
        self.buf = []

    def write(self, t):
        self.s.write(t)
        self.buf.append(t)

    def flush(self):
        self.s.flush()

    def get(self):
        return "".join(self.buf)


tee = Tee(sys.stdout)
sys.stdout = tee


def save():
    RESULTS_DIR.mkdir(exist_ok=True)
    p = RESULTS_DIR / f"try_it_{datetime.now().strftime('%Y-%m-%d_%H%M%S')}.txt"
    p.write_text(tee.get(), encoding="utf-8")
    print(f"\nSession saved to: {p}")


def main():
    print("=" * 70)
    print(" TRY IT -- ask a research question, see the full agent trace")
    print("=" * 70)
    print("\nTip: ask 2-3 questions joined with '?' or 'and' to trigger plan-and-execute.")
    print("Tip: include 'force_search_failure' to see graceful degradation.")
    print("Tip: ask about 'hiring and headcount' to see contradiction detection.")
    print("Type 'quit' to exit.\n")

    try:
        with httpx.Client(timeout=15.0) as client:
            try:
                client.get(f"{BASE_URL}/health")
            except httpx.ConnectError:
                print("ERROR: server not running. Start it: uvicorn app.main:app --reload --port 8002")
                save()
                return

            while True:
                q = input("Your question (or 'quit'): ").strip()
                if q.lower() == "quit" or not q:
                    break
                resp = client.post(f"{BASE_URL}/research", json={"question": q})
                b = resp.json()
                print("\n" + "-" * 70)
                print(f"  mode: {b['mode']}" + (f"  plan: {b['plan']}" if b.get("plan") else ""))
                print(f"  iterations: {b['iterations_used']}  tool_calls: {b['tool_calls_used']}")
                print(f"  draft: {b['draft'][:300]}")
                print(f"  self_check_issues: {b['self_check_issues']}")
                print(f"  unresolved_assumptions: {b['unresolved_assumptions']}")
                print(f"  confidence: {b['confidence']}   degraded: {b['degraded']}")
                print("-" * 70 + "\n")
    except KeyboardInterrupt:
        pass

    print("\nGoodbye.")
    save()


if __name__ == "__main__":
    main()
