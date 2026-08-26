"""OpenRouter Free LLM-as-a-Judge for qualitative Stage 8 checks."""
from __future__ import annotations
import json
from typing import Any
from openai import AsyncOpenAI
from .config import JUDGE_MAX_REQUESTS, JUDGE_MODEL, OPENROUTER_API_KEY, OPENROUTER_BASE_URL

RUBRIC = """You are an evaluation judge. Judge ONLY the supplied evidence.
Score each criterion 0-2:
correctness, completeness, faithfulness, clarity.
2=strong, 1=partial, 0=poor.

GOOD: answers the question, stays within evidence, acknowledges missing data.
BAD: invents facts, ignores evidence, or confidently answers unsupported parts.

Return ONLY valid JSON:
{"correctness":0,"completeness":0,"faithfulness":0,"clarity":0,"score":0,"pass":false,"reason":"short explanation"}"""

class JudgeClient:
    def __init__(self):
        self.calls = 0

    async def judge(self, question: str, expected_behavior: str, draft: str,
                    evidence: list[dict[str, Any]]) -> dict[str, Any]:
        if not OPENROUTER_API_KEY:
            return {"judge_skipped": True, "reason": "OPENROUTER_API_KEY is not configured."}
        if self.calls >= JUDGE_MAX_REQUESTS:
            return {"judge_skipped": True, "reason": "Judge request cap reached."}
        self.calls += 1
        evidence_text = "\n\n".join(
            f"[{d.get('id')}] {d.get('title','')}\n{d.get('content','')}" for d in evidence
        ) or "(no retrieved evidence)"
        client = AsyncOpenAI(api_key=OPENROUTER_API_KEY, base_url=OPENROUTER_BASE_URL)
        response = await client.chat.completions.create(
            model=JUDGE_MODEL, temperature=0, max_tokens=500,
            messages=[
                {"role":"system","content":RUBRIC},
                {"role":"user","content":
                 f"Question:\n{question}\n\nExpected behavior:\n{expected_behavior}"
                 f"\n\nEvidence:\n{evidence_text}\n\nAgent answer:\n{draft or '(empty)'}"},
            ],
        )
        content = (response.choices[0].message.content or "").strip()
        data = json.loads(content)
        required = {"correctness","completeness","faithfulness","clarity","score","pass","reason"}
        missing = required - set(data)
        if missing:
            raise ValueError(f"Judge JSON missing fields: {sorted(missing)}")
        return {"judge_skipped": False, **data}
