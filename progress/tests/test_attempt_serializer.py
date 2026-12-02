"""Tests for the progress app: practice flow, mastery, spaced repetition."""

import pytest

from progress.serializers import QuestionAttemptSerializer

pytestmark = pytest.mark.django_db


class TestQuestionAttemptSerializer:
    """Trust boundary: is_correct is computed server-side — a client must not
    be able to declare their own answer correct."""

    def test_is_correct_computed_from_selected_option(
        self, user, question_with_options
    ):
        question, options = question_with_options
        correct = options[1]

        serializer = QuestionAttemptSerializer(
            data={
                "question": question.pk,
                "selected_answer": correct.pk,
                "is_correct": False,  # client lies — server must override
            }
        )
        serializer.is_valid(raise_exception=True)
        attempt = serializer.save(user=user)

        assert attempt.is_correct is True

    def test_wrong_option_marks_attempt_incorrect(self, user, question_with_options):
        question, options = question_with_options
        wrong = options[0]

        serializer = QuestionAttemptSerializer(
            data={
                "question": question.pk,
                "selected_answer": wrong.pk,
                "is_correct": True,  # client lies the other way
            }
        )
        serializer.is_valid(raise_exception=True)
        attempt = serializer.save(user=user)

        assert attempt.is_correct is False
