"""Regression tests for the subjects app."""

from unittest.mock import Mock

import pytest

from subjects.models import Subject
from subjects.views import ChapterViewSet, SubjectViewSet

pytestmark = pytest.mark.django_db


class TestSearchFields:
    """Regression: SubjectViewSet.search_fields listed 'title' — Subject has
    'name', so any ?search= request 500'd with FieldError."""

    def test_search_fields_exist_on_model(self):
        model_fields = {f.name for f in Subject._meta.get_fields()}
        for field in SubjectViewSet.search_fields:
            root = field.split("__")[0]
            assert root in model_fields, f"{root} missing on Subject"


class TestNestedChapterScoping:
    """Regression: /subjects/<pk>/chapters/ ignored subject_pk and returned
    every chapter in the database."""

    def _viewset(self, kwargs):
        view = ChapterViewSet()
        view.kwargs = kwargs
        view.request = Mock()
        view.format_kwarg = None
        return view

    def test_nested_route_scopes_to_subject(self, subject, chapter, discipline):
        other = Subject.objects.create(name="Physics", code="PH101")
        other.chapters.create(
            title="Other Ch",
            chapter_number=201,
            content="x",
            estimated_duration_hours=1,
        )

        qs = self._viewset({"subject_pk": subject.pk}).get_queryset()
        assert list(qs) == [chapter]

    def test_flat_context_returns_all(self, subject, chapter):
        qs = self._viewset({}).get_queryset()
        assert chapter in qs
