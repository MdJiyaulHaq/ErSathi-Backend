"""Tests for the activity heatmap endpoint.

The heatmap aggregates Point rows by date, excluding BONUS and SYSTEM types,
and computes activity levels (0-5) based on count thresholds.
"""

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from gamification.models import Point
from gamification.services import award_points

pytestmark = pytest.mark.django_db


class TestActivityHeatmap:
    """GET /api/v1/gamification/activity/heatmap/?days=365"""

    def test_empty_user_returns_all_zeros(self, user):
        """A user with no activity returns zeros for every requested day."""
        client = APIClient()
        client.force_authenticate(user=user)

        response = client.get("/api/v1/gamification/activity/heatmap/?days=30")
        assert response.status_code == 200
        data = response.json()

        assert len(data) == 30
        for day in data:
            assert day["count"] == 0
            assert day["level"] == 0

    def test_single_day_activity(self, user):
        """Activity on one day returns the correct level."""
        client = APIClient()
        client.force_authenticate(user=user)

        # Create a PRACTICE point today
        award_points(
            user=user,
            value=2,
            reason="Practice session",
            type=Point.PointType.PRACTICE,
        )

        response = client.get("/api/v1/gamification/activity/heatmap/?days=7")
        assert response.status_code == 200
        data = response.json()

        assert len(data) == 7
        today = timezone.localdate().isoformat()
        today_entry = next(d for d in data if d["date"] == today)
        assert today_entry["count"] == 1
        assert today_entry["level"] == 1  # 1 activity = level 1

    def test_multi_day_activity(self, user):
        """Activity across multiple days aggregates correctly."""
        client = APIClient()
        client.force_authenticate(user=user)

        today = timezone.localdate()
        yesterday = today - timezone.timedelta(days=1)

        # Create points on different days
        award_points(
            user=user,
            value=2,
            reason="Practice session",
            type=Point.PointType.PRACTICE,
        )
        # Manually set created_at to yesterday for a second point
        p = award_points(
            user=user,
            value=25,
            reason="Exam completed",
            type=Point.PointType.EXAM,
        )
        p.created_at = timezone.now() - timezone.timedelta(days=1)
        p.save()

        response = client.get("/api/v1/gamification/activity/heatmap/?days=7")
        assert response.status_code == 200
        data = response.json()

        assert len(data) == 7
        today_entry = next(d for d in data if d["date"] == today.isoformat())
        yesterday_entry = next(d for d in data if d["date"] == yesterday.isoformat())

        assert today_entry["count"] == 1
        assert today_entry["level"] == 1
        assert yesterday_entry["count"] == 1
        assert yesterday_entry["level"] == 1

    def test_bonus_and_system_excluded(self, user):
        """BONUS and SYSTEM points are excluded from activity counts."""
        client = APIClient()
        client.force_authenticate(user=user)

        # Create a BONUS point (streak milestone)
        award_points(
            user=user,
            value=10,
            reason="7-day streak",
            type=Point.PointType.BONUS,
        )
        # Create a SYSTEM point
        award_points(
            user=user,
            value=5,
            reason="System adjustment",
            type=Point.PointType.SYSTEM,
        )
        # Create a PRACTICE point (should count)
        award_points(
            user=user,
            value=2,
            reason="Practice session",
            type=Point.PointType.PRACTICE,
        )

        response = client.get("/api/v1/gamification/activity/heatmap/?days=7")
        assert response.status_code == 200
        data = response.json()

        today = timezone.localdate().isoformat()
        today_entry = next(d for d in data if d["date"] == today)

        # Only PRACTICE counts
        assert today_entry["count"] == 1
        assert today_entry["level"] == 1

    def test_level_thresholds(self, user):
        """Activity levels are computed correctly based on count."""
        client = APIClient()
        client.force_authenticate(user=user)

        # Create 25 PRACTICE points today (level 5: 20+)
        for _ in range(25):
            award_points(
                user=user,
                value=2,
                reason="Practice session",
                type=Point.PointType.PRACTICE,
            )

        response = client.get("/api/v1/gamification/activity/heatmap/?days=1")
        assert response.status_code == 200
        data = response.json()

        assert len(data) == 1
        assert data[0]["count"] == 25
        assert data[0]["level"] == 5

    def test_days_parameter_clamped(self, user):
        """The days parameter is clamped to 1-365."""
        client = APIClient()
        client.force_authenticate(user=user)

        # Request 1000 days → clamped to 365
        response = client.get("/api/v1/gamification/activity/heatmap/?days=1000")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 365

        # Request 0 days → clamped to 1
        response = client.get("/api/v1/gamification/activity/heatmap/?days=0")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1

    def test_default_days_is_365(self, user):
        """Default days parameter is 365."""
        client = APIClient()
        client.force_authenticate(user=user)

        response = client.get("/api/v1/gamification/activity/heatmap/")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 365

    def test_requires_authentication(self):
        """Unauthenticated requests are rejected."""
        client = APIClient()
        response = client.get("/api/v1/gamification/activity/heatmap/")
        assert response.status_code == 401

    def test_contribution_points_count(self, user):
        """CONTRIBUTION points (question submits, reviews, etc.) are counted."""
        client = APIClient()
        client.force_authenticate(user=user)

        # Create CONTRIBUTION points
        award_points(
            user=user,
            value=5,
            reason="Question submitted",
            type=Point.PointType.CONTRIBUTION,
        )
        award_points(
            user=user,
            value=20,
            reason="Question approved",
            type=Point.PointType.CONTRIBUTION,
        )

        response = client.get("/api/v1/gamification/activity/heatmap/?days=1")
        assert response.status_code == 200
        data = response.json()

        assert len(data) == 1
        assert data[0]["count"] == 2
        assert data[0]["level"] == 2  # 2 activities = level 2
