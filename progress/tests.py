"""Regression tests for the progress app."""

import pytest
from django.urls import resolve

from progress.models import ChapterProgress, QuestionAttempt
from progress.serializers import QuestionAttemptSerializer
from progress.views import ChapterProgressViewSet

pytestmark = pytest.mark.django_db


class TestChapterProgressSave:
    """Regression: models.py imported timezone from datetime (no .now()),
    so save() crashed at 100% completion."""

    def test_completion_at_100_sets_completion_date(self, user, chapter):
        progress = ChapterProgress.objects.create(
            student=user, chapter=chapter, completion_percentage=100
        )
        assert progress.completion_date is not None

    def test_below_100_leaves_completion_date_null(self, user, chapter):
        progress = ChapterProgress.objects.create(
            student=user, chapter=chapter, completion_percentage=50
        )
        assert progress.completion_date is None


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
        attempt = serializer.save(student=user)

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
        attempt = serializer.save(student=user)

        assert attempt.is_correct is False


class TestChapterProgressRouting:
    """Regression: /progress/chapter-progress/ was routed to
    QuestionAttemptViewSet — ChapterProgressViewSet was unreachable."""

    def test_chapter_progress_route_uses_correct_viewset(self):
        match = resolve("/api/v1/progress/chapter-progress/")
        assert match.func.cls is ChapterProgressViewSet
