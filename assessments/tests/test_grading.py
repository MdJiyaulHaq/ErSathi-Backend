"""Tests for the exam engine: sections, pool draws, frozen papers,
retakes, and negative-marking grading."""

from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from assessments.models import Exam, ExamAttempt
from assessments.serializers import ExamAttemptSerializer
from questions.models import AnswerOption

pytestmark = pytest.mark.django_db


class TestGrading:
    """Answers validate against the frozen paper; scoring follows the
    exam's rule — IOE-style negative marking included."""

    def _wrong_option(self, question):
        return AnswerOption.objects.filter(question=question, is_correct=False).first()

    def test_correct_answer_scores_marks(self, user, exam, published_questions):
        attempt = exam.start_attempt(user)
        fixed = published_questions[0]
        correct = AnswerOption.objects.get(question=fixed, is_correct=True)
        attempt.record_answer(slot=1, selected_option=correct)
        attempt.submit()

        assert attempt.raw_score == Decimal("2.00")
        assert attempt.status == ExamAttempt.Status.COMPLETED

    def test_all_or_nothing_wrong_scores_zero(self, user, exam):
        attempt = exam.start_attempt(user)
        for item in attempt.paper.all():
            attempt.record_answer(
                slot=item.slot, selected_option=self._wrong_option(item.question)
            )
        attempt.submit()
        assert attempt.raw_score == Decimal("0.00")

    def test_negative_marking_deducts_fraction(self, user, exam):
        """IOE entrance: 10% of a question's marks per wrong answer."""
        exam.scoring_rule = Exam.ScoringRule.PARTIAL_NEGATIVE
        exam.save()
        attempt = exam.start_attempt(user)
        for item in attempt.paper.all():
            attempt.record_answer(
                slot=item.slot, selected_option=self._wrong_option(item.question)
            )
        attempt.submit()

        # 3 wrong 2-mark answers * -0.10 fraction = -0.60
        assert attempt.raw_score == Decimal("-0.60")
        assert all(
            item.marks_awarded == Decimal("-0.20") for item in attempt.paper.all()
        )

    def test_unanswered_scores_zero(self, user, exam):
        attempt = exam.start_attempt(user)
        attempt.submit()
        assert attempt.raw_score == Decimal("0.00")
        assert all(item.is_correct is None for item in attempt.paper.all())

    def test_foreign_option_rejected(self, user, exam, published_questions):
        attempt = exam.start_attempt(user)
        stranger = AnswerOption.objects.create(
            question=published_questions[2], text="stranger"
        )
        with pytest.raises(ValidationError):
            attempt.record_answer(slot=1, selected_option=stranger)

    def test_unknown_slot_rejected(self, user, exam):
        attempt = exam.start_attempt(user)
        with pytest.raises(ValidationError):
            attempt.record_answer(slot=99, selected_option=None)

    def test_cannot_answer_after_submit(self, user, exam, published_questions):
        attempt = exam.start_attempt(user)
        attempt.submit()
        correct = AnswerOption.objects.get(
            question=published_questions[0], is_correct=True
        )
        with pytest.raises(ValidationError):
            attempt.record_answer(slot=1, selected_option=correct)

    def test_cannot_submit_twice(self, user, exam):
        attempt = exam.start_attempt(user)
        attempt.submit()
        with pytest.raises(ValidationError):
            attempt.submit()

    def test_tutor_mode_reveals_correctness(self, user, exam, published_questions):
        attempt = exam.start_attempt(user, mode=Exam.FeedbackMode.TUTOR)
        correct = AnswerOption.objects.get(
            question=published_questions[0], is_correct=True
        )
        _, is_correct = attempt.record_answer(slot=1, selected_option=correct)
        assert is_correct is True

    def test_scores_not_client_writable(self):
        """Trust boundary: grading fields are read-only."""
        serializer = ExamAttemptSerializer(
            data={"raw_score": "100", "status": "completed"}
        )
        serializer.is_valid()
        assert "raw_score" not in serializer.validated_data
        assert "status" not in serializer.validated_data
