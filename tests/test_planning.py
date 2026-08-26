"""Proves the react vs plan-and-execute decision -- 'use planning only
when the task needs multiple dependent steps'."""
from app.services.planning import decompose, needs_plan


def test_simple_question_does_not_need_a_plan():
    assert needs_plan("What was Q3 revenue?") is False


def test_multi_part_question_needs_a_plan():
    assert needs_plan("What was Q3 revenue? What is retention? What is the roadmap?") is True


def test_and_joined_multi_part_question_needs_a_plan():
    assert needs_plan("Tell me about revenue and retention and headcount and roadmap") is True


def test_decompose_splits_into_separate_sub_questions():
    parts = decompose("What was Q3 revenue? What is customer retention?")
    assert len(parts) == 2
    assert all(p.endswith("?") for p in parts)
