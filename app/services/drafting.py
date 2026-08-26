"""
Builds a cited draft from search results via a real LLM call.

Every claim must trace back to a specific [docN] citation marker --
self_check.py's missing_data / unsupported_claims rules key off of
this exact marker format, so the LLM is instructed to use it and any
citation to a doc ID that wasn't actually retrieved is stripped by
_validate_citations() before the draft is returned.

Two prompt versions exist side by side (see PROMPT_VERSIONS) so Stage 8
can run the identical 25 eval cases against both without touching this
file. If OPENROUTER_API_KEY is not configured, draft_from_results()
falls back to the old deterministic template drafter so tests / CI can
run fully offline -- this is a deliberate fallback, not a silent
degradation: callers can check via `used_llm` on the returned trace
info if they need to know which path ran (see agent.py).
"""
from __future__ import annotations

import logging
import os
import re
from typing import Literal

from openai import AsyncOpenAI

logger = logging.getLogger(__name__)

# Split on '. ' (period followed by space/end), NOT on every '.', so
# decimal numbers like "4.2 million" don't get truncated at the decimal
# point. Used only by the offline fallback drafter.
SENTENCE_SPLIT = re.compile(r"(?<=[a-z])\.\s+")

CITATION_PATTERN = re.compile(r"\[(doc\d+)\]")

PromptVersion = Literal["v1", "v2"]

DEFAULT_MODEL = os.getenv("OPENROUTER_MODEL", "openrouter/free")
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

_SYSTEM_PROMPT_V1 = """
You are a research-brief drafting assistant. You are given a question
and a set of retrieved documents (each with an id like "doc1" and its
content). Write a concise research brief that answers the question
using ONLY the retrieved documents.

RULES:
- Every factual claim must be immediately followed by a citation marker
  in the exact form [docN], where docN is the id of the document that
  supports that claim. Use the id exactly as given, e.g. [doc1].
- Never cite a document id that was not provided to you.
- Never state a claim that is not directly supported by at least one
  retrieved document. Do not fill gaps with outside knowledge.
- If the retrieved documents do not contain enough information to
  answer part of the question, say so plainly in the brief rather than
  guessing.
- If two retrieved documents contradict each other, do not silently
  pick one -- mention that the sources disagree.
- Do not use absolute/overconfident language ("definitely",
  "guaranteed", "certainly", "always", "never fails") unless a source
  uses that exact language itself.
- Output plain text only: no markdown headers, no preamble like "Here
  is the brief", just the brief itself.
""".strip()

_SYSTEM_PROMPT_V2 = _SYSTEM_PROMPT_V1 + """

ADDITIONAL RULE (v2):
- When retrieved sources conflict or leave part of the question
  unanswered, do not attempt to resolve or paper over it. State
  explicitly, in its own sentence, what is unresolved or contradictory
  and which documents are involved, e.g. "Sources disagree: [doc3]
  indicates X while [doc4] indicates Y."
""".strip()

PROMPT_VERSIONS: dict[str, str] = {
    "v1": _SYSTEM_PROMPT_V1,
    "v2": _SYSTEM_PROMPT_V2,
}


def get_prompt_versions() -> dict[str, str]:
    """Expose available prompt versions (used by Stage 8's evaluator)."""
    return dict(PROMPT_VERSIONS)


def _build_user_message(question: str, search_results: list[dict]) -> str:
    if not search_results:
        docs_block = "(no documents retrieved)"
    else:
        docs_block = "\n\n".join(
            f"[{doc['id']}] {doc.get('title', '')}\n{doc['content']}"
            for doc in search_results
        )

    return f"Question: {question}\n\nRetrieved documents:\n{docs_block}"


def _validate_citations(draft: str, search_results: list[dict]) -> str:
    """
    Strips citation markers referencing doc ids that were not actually
    retrieved, replacing them with an explicit [uncited] marker instead
    of silently leaving a fabricated citation in place. This is what
    keeps self_check.py's missing_data/unsupported_claims rules honest
    against a model that invents a plausible-looking [docN].
    """
    valid_ids = {doc["id"] for doc in search_results}

    def _replace(match: re.Match) -> str:
        doc_id = match.group(1)
        return match.group(0) if doc_id in valid_ids else "[uncited]"

    return CITATION_PATTERN.sub(_replace, draft)


def _template_draft_from_results(question: str, search_results: list[dict]) -> str:
    """
    The original deterministic template drafter. Used as a fallback
    when no OPENROUTER_API_KEY is configured, so the agent (and tests)
    can run fully offline without a network dependency.
    """
    if not search_results:
        return ""
    lines = [f"Research brief: {question}"]
    for doc in search_results:
        sentences = SENTENCE_SPLIT.split(doc["content"])
        first_sentence = sentences[0].strip()
        if not first_sentence.endswith("."):
            first_sentence += "."
        lines.append(f"According to [{doc['id']}]: {first_sentence}")
    return " ".join(lines)


async def _llm_draft_from_results(
    question: str,
    search_results: list[dict],
    prompt_version: PromptVersion,
    api_key: str,
    model: str,
) -> str:
    if not search_results:
        return ""

    client = AsyncOpenAI(api_key=api_key, base_url=OPENROUTER_BASE_URL)

    system_prompt = PROMPT_VERSIONS[prompt_version]
    user_message = _build_user_message(question, search_results)

    response = await client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
        temperature=0.2,
        max_tokens=1200,
    )

    if not response.choices:
        raise RuntimeError("LLM returned no choices")

    choice = response.choices[0]
    draft = (choice.message.content or "").strip()

    if not draft:
        raise RuntimeError("LLM returned an empty draft")

    # Many free-tier OpenRouter models cap output well below the
    # max_tokens we request (or spend part of the budget on hidden
    # reasoning before the visible content), producing a draft that cuts
    # off mid-sentence. This is silent damage if we don't check for it --
    # a truncated draft still "looks" like a normal string. Surface it
    # loudly rather than returning half a sentence as if it were complete.
    finish_reason = getattr(choice, "finish_reason", None)
    ends_mid_sentence = bool(draft) and draft[-1] not in ".!?\"'\u201d]"

    if finish_reason == "length" or ends_mid_sentence:
        logger.warning(
            "Draft appears truncated (finish_reason=%s, ends_mid_sentence=%s, "
            "model=%s). Consider raising max_tokens further, or switching "
            "OPENROUTER_MODEL away from a generic free-tier alias to a "
            "specific model with a larger effective output budget. "
            "Truncated draft: %r",
            finish_reason,
            ends_mid_sentence,
            model,
            draft[-80:],
        )
        raise RuntimeError(
            f"LLM output appears truncated (finish_reason={finish_reason}). "
            "Not returning a partial draft as if it were complete -- see "
            "logs for details. Try a different OPENROUTER_MODEL."
        )

    if draft.startswith("```"):
        draft = re.sub(r"^```(?:text)?\s*", "", draft, flags=re.IGNORECASE)
        draft = re.sub(r"\s*```$", "", draft).strip()

    return _validate_citations(draft, search_results)


async def draft_from_results(
    question: str,
    search_results: list[dict],
    prompt_version: PromptVersion = "v1",
) -> str:
    """
    Builds a cited research brief. Uses a real LLM call when
    OPENROUTER_API_KEY is configured; falls back to the deterministic
    template drafter otherwise.

    NOTE: this is now async (it was sync before the LLM rebuild) --
    agent.py's callers await it.
    """
    if not search_results:
        return ""

    api_key = os.getenv("OPENROUTER_API_KEY", "").strip()

    if not api_key:
        return _template_draft_from_results(question, search_results)

    return await _llm_draft_from_results(
        question,
        search_results,
        prompt_version,
        api_key,
        DEFAULT_MODEL,
    )
