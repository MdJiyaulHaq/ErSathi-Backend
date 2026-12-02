"""Tests for the exam engine: sections, pool draws, frozen papers,
retakes, and negative-marking grading."""

import pytest

from assessments.models import Exam, ExamSection, SectionItem, SectionPool


@pytest.fixture
def exam(staff_user, published_questions, draft_question):
    """One fixed question + a pool drawing 2 of the 3 published questions.

    draft_question lives in the same chapter but is NOT published — it
    must never reach a paper.
    """
    exam = Exam.objects.create(
        title="Maths Mock 1",
        duration=60,
        pass_score=50,
        created_by=staff_user,
    )
    fixed = ExamSection.objects.create(
        exam=exam,
        title="Compulsory",
        position=1,
        kind=ExamSection.Kind.FIXED,
        shuffle_questions=False,
    )
    SectionItem.objects.create(
        section=fixed, question=published_questions[0], position=1
    )
    pool = ExamSection.objects.create(
        exam=exam, title="Random draws", position=2, kind=ExamSection.Kind.POOL
    )
    rule = SectionPool.objects.create(section=pool, draw_count=2)
    rule.chapters.add(published_questions[0].chapter)
    return exam
