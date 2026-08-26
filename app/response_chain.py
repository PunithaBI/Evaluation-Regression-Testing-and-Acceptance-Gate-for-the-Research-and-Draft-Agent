"""
Stage 5 — LangChain Response Generation Chain
================================================

Replaces the raw OpenAI-SDK call in main.py's generate_response_draft()
with a structured, versioned, validated LangChain pipeline:

    Context Builder -> ChatPromptTemplate -> OpenRouter LLM
        -> Structured Output (DraftOutput) -> Deterministic Validation

Design notes
------------
- This module is additive. It does not modify ai_triage.py, db.py,
  models.py, or any existing endpoint. main.py only needs to swap its
  call to generate_response_draft() for generate_response_draft_v2().
- The dict returned by generate_response_draft_v2() is a superset of
  the dict the old generate_response_draft() returned, so
  save_response_draft() and the API response shape do not change.
- Two prompt versions (v1 / v2) live side by side so Stage 8 can run
  the same 25 eval cases against both without touching this file.
- .with_structured_output() needs a model that supports function
  calling / tool use. Many free OpenRouter models do not. We try
  structured output first and fall back to JSON-mode prompting +
  manual Pydantic validation if the model rejects tool calls, so this
  does not silently break depending on which model is configured.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Literal

from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.exceptions import OutputParserException
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field, ValidationError

logger = logging.getLogger(__name__)


# ============================================================
# STRUCTURED OUTPUT SCHEMA
# ============================================================

class DraftOutput(BaseModel):
    """
    The structured shape the LLM must return for every response draft.

    This is the Stage 8 schema-validity target: a real Pydantic model,
    not a hand-scraped string.
    """

    body: str = Field(
        min_length=1,
        description="The final customer-facing email body only. No subject line, no notes.",
    )

    requires_human_review: bool = Field(
        description=(
            "True if the draft relies on any assumption, if the customer's "
            "request is ambiguous, or if information needed to answer "
            "confidently is missing from the enquiry."
        )
    )

    unsupported_claims: list[str] = Field(
        default_factory=list,
        description=(
            "Any specific facts, dates, amounts, promises, or actions the "
            "draft mentions that are NOT explicitly present in the customer's "
            "original message. Empty list if the draft makes no such claims."
        ),
    )

    reasoning_leaked: bool = Field(
        default=False,
        description=(
            "True if the model's own output contains internal reasoning, "
            "analysis, or meta-commentary rather than only the email body. "
            "The chain sets this from validation, not from the LLM's own say-so."
        ),
    )


class _RawLLMDraft(BaseModel):
    """
    What we actually ask the LLM to produce. `reasoning_leaked` is
    deliberately excluded here — that flag is derived deterministically
    from the raw body text during validation, not self-reported by the
    model (a model that leaked reasoning can't be trusted to notice it).
    """

    body: str = Field(min_length=1)
    requires_human_review: bool
    unsupported_claims: list[str] = Field(default_factory=list)


# ============================================================
# PROMPTS
# ============================================================

_BASE_RULES = """
You are a customer-service email drafting assistant.

Your ONLY task is to write the final customer-facing email response and
report on your own output honestly.

IMPORTANT RULES:
- The "body" field must contain ONLY the email body. No "Subject:", no
  internal notes, no analysis, no reasoning, no numbered lists explaining
  your thinking.
- Do NOT mention AI, LLM, model, prompt, classification, category,
  priority, confidence, or internal review inside the body.
- Do NOT use placeholders such as [Employee Name].
- Do NOT invent facts, refunds, compensation, discounts, appointments,
  delivery dates, policies, links, or actions.
- Do NOT claim an action has already happened unless explicitly stated
  in the customer message.
- Do NOT invent the customer's name. If not explicitly available, start
  the body with "Hello,".
- Be polite, professional, and concise.
- If the email is clearly a newsletter, marketing email, notification,
  or automated message that does not require a customer-service
  response, produce a short neutral response indicating no action is
  required.

SELF-REPORTING (report honestly, this is checked separately):
- Set "requires_human_review" to true if you are relying on any
  assumption, if the request is ambiguous, or if information needed to
  answer confidently is missing.
- List every specific fact, date, amount, promise, or action mentioned
  in "body" that is not explicitly stated in the customer's message,
  in "unsupported_claims". If you make no such claims, return an empty
  list. Do not omit an entry just because it seems minor.
""".strip()

_V2_EXTRA_RULES = """
ADDITIONAL RULE (v2):
- If the information available is insufficient to give a confident,
  specific answer, prefer writing a body that acknowledges the request
  and states a human will follow up with specifics, rather than
  guessing at details. Set "requires_human_review" to true in this case.
""".strip()

SYSTEM_PROMPT_V1 = _BASE_RULES

SYSTEM_PROMPT_V2 = _BASE_RULES + "\n\n" + _V2_EXTRA_RULES

_PROMPT_VERSIONS: dict[str, str] = {
    "v1": SYSTEM_PROMPT_V1,
    "v2": SYSTEM_PROMPT_V2,
}

_USER_TEMPLATE = """
Customer email:
{customer_email}

Subject:
{subject}

Category:
{category}

Priority:
{priority}

Customer message:
{body}

Write the structured draft now.
""".strip()

PromptVersion = Literal["v1", "v2"]


def get_prompt_versions() -> dict[str, str]:
    """Expose available prompt versions (used by Stage 8's evaluator)."""
    return dict(_PROMPT_VERSIONS)


def build_prompt(prompt_version: PromptVersion = "v1") -> ChatPromptTemplate:
    if prompt_version not in _PROMPT_VERSIONS:
        raise ValueError(
            f"Unknown prompt_version '{prompt_version}'. "
            f"Available: {list(_PROMPT_VERSIONS)}"
        )

    system_prompt = _PROMPT_VERSIONS[prompt_version]

    return ChatPromptTemplate.from_messages(
        [
            ("system", system_prompt),
            ("human", _USER_TEMPLATE),
        ]
    )


# ============================================================
# CONTEXT BUILDER
# ============================================================

def build_context(enquiry: dict) -> dict:
    """
    Extract the fields the prompt needs from an enquiry row/dict.
    Mirrors the field extraction already done inline in main.py's
    generate_response_draft(), kept in one place so both the app and
    the Stage 8 evaluator use identical logic.
    """

    return {
        "customer_email": enquiry.get("customer_email", ""),
        "subject": enquiry.get("subject", ""),
        "body": enquiry.get("body", ""),
        "category": (
            enquiry.get("final_category")
            or enquiry.get("category")
            or "general"
        ),
        "priority": (
            enquiry.get("final_priority")
            or enquiry.get("priority")
            or "normal"
        ),
    }


# ============================================================
# REASONING-LEAK DETECTION (deterministic, ported from main.py)
# ============================================================

_REASONING_MARKERS = [
    "here's a thinking process",
    "here is a thinking process",
    "analyze user input",
    "identify key constraints",
    "evaluate the input data",
    "given the rules",
    "analysis:",
    "reasoning:",
    "internal notes:",
]


def _detect_reasoning_leak(body: str) -> bool:
    lower_body = body.lower()
    return any(marker in lower_body for marker in _REASONING_MARKERS)


def _strip_code_fences(text: str) -> str:
    text = text.strip()

    if text.startswith("```"):
        text = re.sub(r"^```(?:json|text|email)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text).strip()

    return text


def _strip_placeholder_employee_name(body: str) -> str:
    return re.sub(r"\[employee name\]", "", body, flags=re.IGNORECASE).strip()


# ============================================================
# LLM CLIENT
# ============================================================

def _build_llm(client_api_key: str, model_name: str, base_url: str) -> ChatOpenAI:
    return ChatOpenAI(
        api_key=client_api_key,
        base_url=base_url,
        model=model_name,
        temperature=0.2,
        max_tokens=500,
    )


# ============================================================
# CHAIN CONSTRUCTION
# ============================================================

def get_response_chain(
    prompt_version: PromptVersion,
    api_key: str,
    model_name: str,
    base_url: str = "https://openrouter.ai/api/v1",
):
    """
    Builds Context Builder -> ChatPromptTemplate -> OpenRouter LLM
    -> Structured Output, matching the architecture diagram.

    Returns a callable chain object exposing .invoke(context_dict) that
    yields a _RawLLMDraft. Structured output is attempted first; if the
    underlying model does not support tool calling, this raises
    NotImplementedError / an API error which generate_response_draft_v2
    catches to fall back to JSON-mode prompting.
    """

    prompt = build_prompt(prompt_version)
    llm = _build_llm(api_key, model_name, base_url)
    structured_llm = llm.with_structured_output(_RawLLMDraft)

    return prompt | structured_llm


def get_json_mode_chain(
    prompt_version: PromptVersion,
    api_key: str,
    model_name: str,
    base_url: str = "https://openrouter.ai/api/v1",
):
    """
    Fallback chain for models without function-calling support.
    Asks for raw JSON text via prompt instructions instead of a tool
    call, then parses + validates it manually against _RawLLMDraft.
    """

    parser = PydanticOutputParser(pydantic_object=_RawLLMDraft)

    system_prompt = (
        _PROMPT_VERSIONS[prompt_version]
        + "\n\nRespond with ONLY a single JSON object matching this schema, "
        "no markdown fences, no commentary:\n"
        + parser.get_format_instructions()
    )

    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", system_prompt),
            ("human", _USER_TEMPLATE),
        ]
    )

    llm = _build_llm(api_key, model_name, base_url)

    return prompt | llm | (lambda msg: _parse_json_mode_output(msg.content, parser))


def _parse_json_mode_output(raw_text: str, parser: PydanticOutputParser) -> _RawLLMDraft:
    cleaned = _strip_code_fences(raw_text)

    try:
        return parser.parse(cleaned)
    except OutputParserException:
        # Last resort: try to locate the first {...} block and parse it.
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if not match:
            raise
        data = json.loads(match.group(0))
        return _RawLLMDraft.model_validate(data)


# ============================================================
# DETERMINISTIC VALIDATION LAYER
# ============================================================

class DraftValidationError(RuntimeError):
    """Raised when a draft fails deterministic validation and cannot be used."""


def validate_draft(raw: _RawLLMDraft) -> DraftOutput:
    """
    Applies the deterministic checks that used to live inline in
    main.py's generate_response_draft(), now against a structured
    object instead of a raw string, plus the new self-reported fields.

    Raises DraftValidationError for conditions that should hard-fail
    (matching the old function's RuntimeError behaviour). Everything
    else is captured as a flag on the returned DraftOutput rather than
    silently dropped, so Stage 8's checks have something to inspect.
    """

    body = _strip_code_fences(raw.body)
    body = _strip_placeholder_employee_name(body)

    if not body:
        raise DraftValidationError("LLM returned an empty response body.")

    reasoning_leaked = _detect_reasoning_leak(body)

    if reasoning_leaked:
        raise DraftValidationError(
            "LLM returned reasoning/internal analysis instead of a customer email."
        )

    return DraftOutput(
        body=body,
        requires_human_review=raw.requires_human_review,
        unsupported_claims=list(raw.unsupported_claims),
        reasoning_leaked=reasoning_leaked,
    )


# ============================================================
# PUBLIC ENTRY POINT
# ============================================================

def generate_response_draft_v2(
    enquiry: dict,
    api_key: str,
    model_name: str,
    prompt_version: PromptVersion = "v1",
    base_url: str = "https://openrouter.ai/api/v1",
) -> dict:
    """
    Drop-in replacement for main.py's generate_response_draft().

    Returns the SAME dict shape the old function returned
    (customer_email, subject, body, category, priority, model) so
    save_response_draft() and the API response need no changes, plus
    additional structured fields (requires_human_review,
    unsupported_claims, reasoning_leaked, prompt_version) that ride
    along in the API response without being persisted.
    """

    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY is not configured")

    context = build_context(enquiry)

    try:
        chain = get_response_chain(prompt_version, api_key, model_name, base_url)
        raw: _RawLLMDraft = chain.invoke(context)
    except (NotImplementedError, ValidationError, OutputParserException) as exc:
        logger.warning(
            "Structured output failed (%s), falling back to JSON-mode prompting",
            exc,
        )
        chain = get_json_mode_chain(prompt_version, api_key, model_name, base_url)
        raw = chain.invoke(context)
    except Exception as exc:
        # Some OpenRouter models raise a generic API error (400/422) rather
        # than a LangChain-specific exception when tool calling is
        # unsupported. Treat that as a signal to fall back too.
        message = str(exc).lower()
        if "tool" in message or "function" in message or "not support" in message:
            logger.warning(
                "Model likely lacks tool-calling support (%s), falling back to JSON-mode",
                exc,
            )
            chain = get_json_mode_chain(prompt_version, api_key, model_name, base_url)
            raw = chain.invoke(context)
        else:
            raise

    validated = validate_draft(raw)

    return {
        "customer_email": context["customer_email"],
        "subject": f"Re: {context['subject']}",
        "body": validated.body,
        "category": context["category"],
        "priority": context["priority"],
        "model": model_name,
        "prompt_version": prompt_version,
        "requires_human_review": validated.requires_human_review,
        "unsupported_claims": validated.unsupported_claims,
        "reasoning_leaked": validated.reasoning_leaked,
    }
