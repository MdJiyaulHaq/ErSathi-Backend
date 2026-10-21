"""Regression tests for the questions app."""

from unittest.mock import Mock

import pytest
from django.urls import resolve
from rest_framework import serializers as drf_serializers

from questions.models import AnswerOption
from questions.serializers import QuestionCreateSerializer
from questions.views import AnswerOptionViewSet

pytestmark = pytest.mark.django_db


class TestQuestionCreateSerializer:
    """Regression: perform_create used to pass created_by while create() set it
    too -> TypeError: multiple values for 'created_by'. Serializer owns it."""

    def _payload(self, subject, chapter):
        return {
            "subject": subject,
            "chapter": chapter,
            "text": "Derivative of x^2?",
            "marks": 1,
            "answer_options": [
                {"text": "x", "is_correct": False},
                {"text": "2x", "is_correct": True},
                {"text": "2", "is_correct": False},
                {"text": "x^2", "is_correct": False},
            ],
        }

    def test_create_sets_created_by_from_request_context(self, user, chapter, subject):
        request = Mock(user=user)
        serializer = QuestionCreateSerializer(context={"request": request})
        question = serializer.create(self._payload(subject, chapter))

        assert question.created_by == user
        assert question.options.count() == 4
        assert question.options.filter(is_correct=True).count() == 1

    def test_requires_exactly_four_options(self, subject, chapter):
        serializer = QuestionCreateSerializer()
        payload = self._payload(subject, chapter)
        payload["answer_options"] = payload["answer_options"][:2]
        with pytest.raises(drf_serializers.ValidationError):
            serializer.validate(payload)

    def test_requires_exactly_one_correct(self, subject, chapter):
        serializer = QuestionCreateSerializer()
        payload = self._payload(subject, chapter)
        payload["answer_options"][1]["is_correct"] = False
        with pytest.raises(drf_serializers.ValidationError):
            serializer.validate(payload)


class TestAnswerOptionViewSet:
    """Regression: the viewset referenced model fields that don't exist
    (created_by, created_at, updated_at) -> 500 on filter/order."""

    def test_filterset_and_ordering_fields_exist_on_model(self):
        model_fields = {f.name for f in AnswerOption._meta.get_fields()}
        for field in AnswerOptionViewSet.filterset_fields:
            assert field in model_fields
        for field in AnswerOptionViewSet.ordering_fields:
            assert field in model_fields

    def test_viewset_is_routed(self):
        match = resolve("/api/v1/questions/options/")
        assert match.func.cls is AnswerOptionViewSet
