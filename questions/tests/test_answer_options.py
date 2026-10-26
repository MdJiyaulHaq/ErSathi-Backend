"""Tests for the typed question bank and single-gate review workflow."""

import pytest
from django.urls import resolve

from questions.models import AnswerOption
from questions.views import AnswerOptionViewSet, QuestionStemViewSet

pytestmark = pytest.mark.django_db


class TestAnswerOptionViewSet:
    """Regression: the viewset referenced model fields that don't exist
    (created_by, created_at, updated_at) -> 500 on filter/order."""

    def test_filterset_and_ordering_fields_exist_on_model(self):
        model_fields = {f.name for f in AnswerOption._meta.get_fields()}
        for field in AnswerOptionViewSet.filterset_fields:
            assert field in model_fields
        for field in AnswerOptionViewSet.ordering_fields:
            assert field in model_fields

    def test_viewsets_are_routed(self):
        assert resolve("/api/v1/questions/options/").func.cls is AnswerOptionViewSet
        assert resolve("/api/v1/questions/stems/").func.cls is QuestionStemViewSet
