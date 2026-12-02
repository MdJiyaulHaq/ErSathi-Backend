"""Tests for the exam engine: sections, pool draws, frozen papers,
retakes, and negative-marking grading."""

from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from assessments.models import ExamAttempt, ExamSection
from questions.models import AnswerOption, Question

pytestmark = pytest.mark.django_db


class TestFrozenPaper:
    """The paper is drawn once from a seed and never re-drawn."""

    def test_start_freezes_paper(self, user, exam, published_questions):
        attempt = exam.start_attempt(user)

        assert attempt.status == ExamAttempt.Status.IN_PROGRESS
        assert attempt.paper.count() == 3  # 1 fixed + 2 drawn
        assert list(attempt.paper.values_list("slot", flat=True)) == [1, 2, 3]
        # marks frozen from the questions (all 2-mark)
        assert all(item.marks == Decimal("2.00") for item in attempt.paper.all())
        # option order snapshotted
        assert all(len(item.shuffled_option_ids) == 2 for item in attempt.paper.all())
        # deadline derived from duration
        assert attempt.deadline is not None

    def test_drafts_never_drawn(self, user, exam, published_questions, draft_question):
        """The review gate is enforced HERE: only published questions
        can ever land on a paper."""
        attempt = exam.start_attempt(user)
        drawn_ids = set(attempt.paper.values_list("question_id", flat=True))
        assert draft_question.id not in drawn_ids
        assert drawn_ids <= {q.id for q in published_questions}

    def test_paper_immutable_after_bank_grows(
        self, user, exam, author, reviewer1, draft_question
    ):
        attempt = exam.start_attempt(user)
        count_before = attempt.paper.count()

        q_new = Question.objects.create(
            chapter=draft_question.chapter, text="New question?", created_by=author
        )
        AnswerOption.objects.create(question=q_new, text="yes", is_correct=True)
        q_new.submit_for_review()
        q_new.record_review(reviewer=reviewer1, decision="approved")

        assert attempt.paper.count() == count_before

    def test_insufficient_pool_rejects_start(self, user, exam):
        pool_section = exam.sections.get(kind=ExamSection.Kind.POOL)
        pool_section.pools.update(draw_count=5)  # only 3 published exist
        with pytest.raises(ValidationError):
            exam.start_attempt(user)
        # the attempt creation rolled back with the draw
        assert ExamAttempt.objects.count() == 0
