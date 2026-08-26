"""
Decides ReAct (single reactive loop) vs. plan-and-execute (decompose into
explicit sub-questions first) -- 'use planning only when the task needs
multiple dependent steps,' per the acceptance gate. A simple question
doesn't need a plan; a genuinely multi-part question does.
"""
import re

MULTI_PART_THRESHOLD = 3


def needs_plan(question: str) -> bool:
    question_marks = question.count("?")
    and_splits = len(re.split(r"\band\b", question, flags=re.IGNORECASE))
    return question_marks >= MULTI_PART_THRESHOLD or and_splits >= MULTI_PART_THRESHOLD


def decompose(question: str) -> list[str]:
    """Splits a multi-part question into individually-searchable sub-questions."""
    parts = re.split(r"\?|\band\b", question, flags=re.IGNORECASE)
    return [p.strip() + "?" for p in parts if p.strip()]
