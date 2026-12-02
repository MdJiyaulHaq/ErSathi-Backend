"""Tests for the progress app: practice flow, mastery, spaced repetition."""

from datetime import timedelta

import pytest
from django.utils import timezone

from core.date_ranges import local_date_bounds
from progress.models import QuestionAttempt, StudyGoal
from progress.services import record_practice_answer

pytestmark = pytest.mark.django_db


class TestStudyGoal:
    """Daily targets — one row per user, progress derived from attempts."""

    def test_default_goal_is_20(self, user):
        goal = StudyGoal.objects.create(user=user)
        assert goal.daily_question_target == 20
        assert goal.is_active is True

    def test_create_upserts_instead_of_duplicating(self, api, user):
        api.force_authenticate(user)
        r1 = api.post("/api/v1/progress/study-goals/", {"daily_question_target": 30})
        assert r1.status_code == 201
        r2 = api.post("/api/v1/progress/study-goals/", {"daily_question_target": 50})
        assert r2.status_code == 200  # updated, not created
        assert StudyGoal.objects.filter(user=user).count() == 1
        assert StudyGoal.objects.get(user=user).daily_question_target == 50

    def test_today_counts_todays_attempts(self, api, user, question_with_options):
        question, options = question_with_options
        StudyGoal.objects.create(user=user, daily_question_target=3)

        record_practice_answer(user=user, question=question, selected_answer=options[1])
        record_practice_answer(user=user, question=question, selected_answer=options[0])

        api.force_authenticate(user)
        response = api.get("/api/v1/progress/study-goals/today/")
        assert response.status_code == 200
        data = response.data
        assert data["target"] == 3
        assert data["answered"] == 2
        assert data["correct"] == 1
        assert data["remaining"] == 1
        assert data["goal_met"] is False

    def test_today_excludes_attempts_outside_local_day(
        self, api, user, question_with_options
    ):
        question, options = question_with_options
        outside = record_practice_answer(
            user=user, question=question, selected_answer=options[0]
        )
        inside = record_practice_answer(
            user=user, question=question, selected_answer=options[1]
        )
        start, end = local_date_bounds(timezone.localdate())
        QuestionAttempt.objects.filter(pk=outside.pk).update(
            answered_at=start - timedelta(microseconds=1)
        )
        QuestionAttempt.objects.filter(pk=inside.pk).update(
            answered_at=end - timedelta(microseconds=1)
        )
        api.force_authenticate(user)

        response = api.get("/api/v1/progress/study-goals/today/")

        assert response.status_code == 200
        assert response.data["answered"] == 1
        assert response.data["correct"] == 1

    def test_today_creates_goal_if_missing(self, api, user):
        api.force_authenticate(user)
        response = api.get("/api/v1/progress/study-goals/today/")
        assert response.status_code == 200
        assert StudyGoal.objects.filter(user=user).exists()

    def test_goal_met_when_target_reached(self, api, user, question_with_options):
        question, options = question_with_options
        StudyGoal.objects.create(user=user, daily_question_target=1)
        record_practice_answer(user=user, question=question, selected_answer=options[1])
        api.force_authenticate(user)
        response = api.get("/api/v1/progress/study-goals/today/")
        assert response.data["goal_met"] is True
        assert response.data["remaining"] == 0
