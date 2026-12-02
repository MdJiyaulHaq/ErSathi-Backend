"""Tests for the typed question bank and single-gate review workflow."""

from unittest.mock import Mock

import pytest
from rest_framework import serializers as drf_serializers

from questions.models import Question
from questions.serializers import QuestionCreateSerializer

pytestmark = pytest.mark.django_db


class TestQuestionCreateSerializer:
    """Regression: perform_create used to pass created_by while create() set it
    too -> TypeError: multiple values for 'created_by'. Serializer owns it."""

    def _payload(self, chapter, **overrides):
        payload = {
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
        payload.update(overrides)
        return payload

    def test_create_sets_created_by_from_request_context(self, user, chapter):
        request = Mock(user=user)
        serializer = QuestionCreateSerializer(context={"request": request})
        question = serializer.create(self._payload(chapter))

        assert question.created_by == user
        assert question.status == Question.Status.DRAFT
        assert question.options.count() == 4
        assert question.options.filter(is_correct=True).count() == 1
        # positions are assigned from list order
        assert list(question.options.values_list("position", flat=True)) == [
            1,
            2,
            3,
            4,
        ]

    def test_rejects_too_few_options(self, chapter):
        serializer = QuestionCreateSerializer()
        payload = self._payload(chapter)
        payload["answer_options"] = payload["answer_options"][:1]
        with pytest.raises(drf_serializers.ValidationError):
            serializer.validate(payload)

    def test_rejects_too_many_options(self, chapter):
        serializer = QuestionCreateSerializer()
        payload = self._payload(chapter)
        payload["answer_options"] = payload["answer_options"] * 3  # 12 options
        with pytest.raises(drf_serializers.ValidationError):
            serializer.validate(payload)

    def test_requires_exactly_one_correct(self, chapter):
        serializer = QuestionCreateSerializer()
        payload = self._payload(chapter)
        payload["answer_options"][1]["is_correct"] = False
        with pytest.raises(drf_serializers.ValidationError):
            serializer.validate(payload)

    def test_true_false_needs_exactly_two_options(self, chapter):
        serializer = QuestionCreateSerializer()
        payload = self._payload(
            chapter,
            question_type=Question.QuestionType.TRUE_FALSE,
            answer_options=[
                {"text": "True", "is_correct": True},
                {"text": "False", "is_correct": False},
                {"text": "Neither", "is_correct": False},
            ],
        )
        with pytest.raises(drf_serializers.ValidationError):
            serializer.validate(payload)

    def test_unsupported_type_rejected(self, chapter):
        serializer = QuestionCreateSerializer()
        payload = self._payload(chapter, question_type=Question.QuestionType.MATCH)
        with pytest.raises(drf_serializers.ValidationError):
            serializer.validate(payload)
