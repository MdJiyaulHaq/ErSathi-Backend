"""Tests for the progress app: practice flow, mastery, spaced repetition."""

import pytest
from django.urls import resolve

from progress.models import ChapterProgress
from progress.views import ChapterProgressViewSet

pytestmark = pytest.mark.django_db


class TestChapterProgressSave:
    """Regression: models.py imported timezone from datetime (no .now()),
    so save() crashed at 100% completion."""

    def test_completion_at_100_sets_completion_date(self, user, chapter):
        progress = ChapterProgress.objects.create(
            user=user, chapter=chapter, completion_percentage=100
        )
        assert progress.completion_date is not None

    def test_below_100_leaves_completion_date_null(self, user, chapter):
        progress = ChapterProgress.objects.create(
            user=user, chapter=chapter, completion_percentage=50
        )
        assert progress.completion_date is None


class TestChapterProgressRouting:
    """Regression: /progress/chapter-progress/ was routed to
    QuestionAttemptViewSet — ChapterProgressViewSet was unreachable."""

    def test_chapter_progress_route_uses_correct_viewset(self):
        match = resolve("/api/v1/progress/chapter-progress/")
        assert match.func.cls is ChapterProgressViewSet
