"""Pydantic request/response models."""
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ResearchRequest(BaseModel):
    question: str = Field(min_length=5, max_length=2000)
    # Optional: which drafting prompt version to use. Defaults to "v1".
    # Lets Stage 8's evaluator run the same question against both
    # versions without any other change to the request shape.
    prompt_version: Literal["v1", "v2"] = "v1"


class SelfCheckIssue(BaseModel):
    type: str
    detail: str


class TraceEntry(BaseModel):
    step: str
    action: str
    observation: str


class ResearchResponse(BaseModel):
    id: str
    question: str
    mode: str
    plan: list[str] | None
    iterations_used: int
    tool_calls_used: int
    tools_used: list[str]
    trace: list[TraceEntry]
    draft: str
    self_check_issues: list[SelfCheckIssue]
    unresolved_assumptions: list[str]
    confidence: float
    degraded: bool
    degraded_reason: str | None
    created_at: datetime


class ErrorDetail(BaseModel):
    type: str
    message: str
    details: dict[str, Any] | None = None


class ErrorEnvelope(BaseModel):
    error: ErrorDetail
