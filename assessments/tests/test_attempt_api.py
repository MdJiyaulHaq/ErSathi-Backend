"""Tests for the exam engine: sections, pool draws, frozen papers,
retakes, and negative-marking grading."""

from unittest.mock import Mock

import pytest

from assessments.models import Exam, ExamSection, SectionItem
from assessments.views import ExamAttemptViewSet
from core.models import User
from questions.models import AnswerOption

pytestmark = pytest.mark.django_db


class TestAttemptAPI:
    """The student flow over HTTP: start -> answer -> submit."""

    def test_full_flow(self, api, user, exam, published_questions):
        api.force_authenticate(user)

        response = api.post(f"/api/v1/assessments/exams/{exam.pk}/start/")
        assert response.status_code == 201
        attempt = response.data
        assert attempt["status"] == "in_progress"
        assert len(attempt["paper"]) == 3

        # options expose only id and text — never the answer key
        for item in attempt["paper"]:
            for option in item["options"]:
                assert set(option) == {"id", "text"}

        attempt_id = attempt["id"]
        correct = AnswerOption.objects.get(
            question=published_questions[0], is_correct=True
        )
        answered = api.post(
            f"/api/v1/assessments/exams/{exam.pk}/attempts/{attempt_id}/answer/",
            {"slot": 1, "selected_option": correct.id},
            format="json",
        )
        assert answered.status_code == 200
        assert "is_correct" not in answered.data  # timed mode: no spoiler

        submitted = api.post(
            f"/api/v1/assessments/exams/{exam.pk}/attempts/{attempt_id}/submit/"
        )
        assert submitted.status_code == 200
        assert submitted.data["raw_score"] == "2.00"
        assert submitted.data["status"] == "completed"

    def test_student_sees_only_own_attempts(
        self, api, user, exam, staff_user, published_questions
    ):
        other = User.objects.create_user(
            username="student2", email="s2@example.com", password="pass12345"
        )
        exam.start_attempt(user)
        exam.start_attempt(other)

        api.force_authenticate(user)
        response = api.get(f"/api/v1/assessments/exams/{exam.pk}/attempts/")
        assert response.status_code == 200
        assert response.data["count"] == 1  # own attempt only

    def test_attempts_scoped_to_exam(self, user, exam, staff_user, published_questions):
        """Regression: nested attempts used to ignore exam_pk."""
        other = Exam.objects.create(
            title="Other Exam", duration=30, created_by=staff_user
        )
        s = ExamSection.objects.create(
            exam=other, title="F", position=1, kind=ExamSection.Kind.FIXED
        )
        SectionItem.objects.create(
            section=s, question=published_questions[0], position=1
        )
        mine = exam.start_attempt(user)
        other.start_attempt(user)

        view = ExamAttemptViewSet()
        view.kwargs = {"exam_pk": exam.pk}
        view.request = Mock(user=user)
        qs = view.get_queryset()
        assert set(qs) == {mine}
