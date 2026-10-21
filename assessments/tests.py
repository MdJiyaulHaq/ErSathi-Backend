"""Regression tests for the assessments app."""

from unittest.mock import Mock

import pytest
from rest_framework.test import APIClient

from assessments.models import Exam, ExamAttempt
from assessments.serializers import ExamAttemptSerializer
from assessments.views import ExamAttemptViewSet

pytestmark = pytest.mark.django_db


@pytest.fixture
def exam(subject, staff_user):
    return Exam.objects.create(
        title="Maths Mock 1",
        subject=subject,
        duration=60,
        passing_score=50,
        created_by=staff_user,
    )


class TestStartExam:
    """Regression: start_exam created attempts without `score` — the field
    is NOT NULL with no default -> IntegrityError on POST."""

    def test_start_creates_attempt_with_zero_score(self, user, exam):
        client = APIClient()
        client.force_authenticate(user=user)

        response = client.post(f"/api/v1/assessments/exams/{exam.pk}/start/")

        assert response.status_code == 201
        attempt = ExamAttempt.objects.get(exam=exam, student=user)
        assert attempt.score == 0
        assert attempt.end_time is not None

    def test_second_start_is_rejected(self, user, exam):
        client = APIClient()
        client.force_authenticate(user=user)
        client.post(f"/api/v1/assessments/exams/{exam.pk}/start/")

        response = client.post(f"/api/v1/assessments/exams/{exam.pk}/start/")

        assert response.status_code == 400
        assert ExamAttempt.objects.filter(exam=exam, student=user).count() == 1


class TestAttemptTrustBoundaries:
    """Trust boundary: score/status must not be client-writable."""

    def test_score_and_status_are_read_only(self):
        serializer = ExamAttemptSerializer(data={"score": 100, "status": "COMPLETED"})
        serializer.is_valid()  # read-only fields are simply ignored
        assert "score" not in serializer.validated_data
        assert "status" not in serializer.validated_data

    def test_owner_cannot_patch_own_attempt(self, user, exam):
        attempt = ExamAttempt.objects.create(exam=exam, student=user, score=0)
        client = APIClient()
        client.force_authenticate(user=user)

        url = f"/api/v1/assessments/exams/{exam.pk}/attempts/{attempt.pk}/"
        response = client.patch(url, {"score": 100}, format="json")

        assert response.status_code in (403, 405)
        attempt.refresh_from_db()
        assert attempt.score == 0


class TestNestedAttemptScoping:
    """Regression: /assessments/exams/<pk>/attempts/ ignored exam_pk."""

    def test_attempts_scoped_to_exam(self, user, exam, subject, staff_user):
        other_exam = Exam.objects.create(
            title="Other Exam",
            subject=subject,
            duration=30,
            passing_score=50,
            created_by=staff_user,
        )
        mine = ExamAttempt.objects.create(exam=exam, student=user, score=0)
        ExamAttempt.objects.create(exam=other_exam, student=user, score=0)

        view = ExamAttemptViewSet()
        view.kwargs = {"exam_pk": exam.pk}
        view.request = Mock(user=user)
        qs = view.get_queryset()

        assert list(qs) == [mine]
