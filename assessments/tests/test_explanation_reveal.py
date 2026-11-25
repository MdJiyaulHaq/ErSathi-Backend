"""Tests for the exam engine: sections, pool draws, frozen papers,
retakes, and negative-marking grading."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from assessments.models import ExamAttempt
from assessments.serializers import ExamAttemptSerializer
from questions.models import AnswerOption

pytestmark = pytest.mark.django_db


class TestExplanationReveal:
    """Paper explanations follow the same reveal gate as correct_option —
    hidden while grading is hidden so they can't leak the answer."""

    def test_timed_hides_explanation_pre_submit(self, user, exam):
        attempt = exam.start_attempt(user)
        data = ExamAttemptSerializer(attempt).data
        assert all(q["explanation"] is None for q in data["paper"])

    def test_timed_reveals_explanation_post_submit(
        self, user, exam, published_questions
    ):
        published_questions[0].explanation = "Because the limit works out."
        published_questions[0].save(update_fields=["explanation"])

        attempt = exam.start_attempt(user)
        attempt.submit()

        data = ExamAttemptSerializer(attempt).data
        by_qid = {q["question_id"]: q for q in data["paper"]}
        assert (
            by_qid[published_questions[0].pk]["explanation"]
            == "Because the limit works out."
        )

    def test_tutor_reveals_explanation_on_answer(
        self, api, user, exam, published_questions
    ):
        """Tutor reveal rides the answer RESPONSE (item.is_correct stays
        null until submit) — same channel as correct_option."""
        published_questions[0].explanation = "expl"
        published_questions[0].save(update_fields=["explanation"])

        api.force_authenticate(user)
        res = api.post(f"/api/v1/assessments/exams/{exam.pk}/start/", {"mode": "tutor"})
        attempt_id = res.data["id"]

        correct = AnswerOption.objects.get(
            question=published_questions[0], is_correct=True
        )
        res = api.post(
            f"/api/v1/assessments/exams/{exam.pk}/attempts/{attempt_id}/answer/",
            {"slot": 1, "selected_option": correct.pk},
        )
        assert res.status_code == 200
        assert res.data["is_correct"] is True
        assert res.data["explanation"] == "expl"

    def test_blank_explanation_serializes_null(self, user, exam, published_questions):
        """A question without an explanation must still expose the key —
        null, not missing — so the frontend can rely on the field."""
        attempt = exam.start_attempt(user)
        attempt.submit()
        data = ExamAttemptSerializer(attempt).data
        assert all("explanation" in q for q in data["paper"])
        assert any(q["explanation"] is None for q in data["paper"])

    def test_completed_paper_uses_prefetched_options(self, user, exam):
        attempt = exam.start_attempt(user)
        attempt.submit()
        attempt = ExamAttempt.objects.prefetch_related("paper__question__options").get(
            pk=attempt.pk
        )

        with CaptureQueriesContext(connection) as queries:
            data = ExamAttemptSerializer(attempt).data

        assert len(data["paper"]) == 3
        assert len(queries.captured_queries) == 2
