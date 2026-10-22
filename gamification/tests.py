# Tests for the gamification app: ledger, leaderboard, streaks.

from datetime import timedelta

import pytest
from django.utils import timezone

from gamification.models import Leaderboard, Point, Streak
from gamification.services import award_points, touch_streak
from progress.services import record_practice_answer

pytestmark = pytest.mark.django_db


class TestPointsLedger:
    def test_award_points_with_source(self, user, question):
        point = award_points(
            user=user,
            value=10,
            reason="First correct answer",
            type=Point.PointType.BONUS,
            source_obj=question,
        )
        assert point.source == question
        assert point.content_type.model == "question"


class TestLeaderboard:
    """Regression: the old signal re-SUMmed the entire ledger on every
    Point insert (O(n) per award). Now each insert is an O(1) increment."""

    def test_award_increments_total(self, user):
        award_points(user=user, value=10)
        award_points(user=user, value=15)
        board = Leaderboard.objects.get(user=user)
        assert board.total_points == 25

    def test_leaderboard_only_grows_on_creation(self, user):
        point = award_points(user=user, value=10)
        point.save()  # an update must not double-count
        assert Leaderboard.objects.get(user=user).total_points == 10


class TestStreak:
    def test_first_activity_starts_streak(self, user):
        streak = touch_streak(user)
        assert streak.current_count == 1
        assert streak.longest_count == 1
        assert streak.last_active_date == timezone.localdate()

    def test_same_day_is_idempotent(self, user):
        touch_streak(user)
        streak = touch_streak(user)
        assert streak.current_count == 1

    def test_consecutive_days_extend(self, user):
        touch_streak(user)
        streak = Streak.objects.get(user=user)
        streak.last_active_date = timezone.localdate() - timedelta(days=1)
        streak.save()
        streak = touch_streak(user)
        assert streak.current_count == 2
        assert streak.longest_count == 2

    def test_gap_resets_streak(self, user):
        touch_streak(user)
        streak = Streak.objects.get(user=user)
        streak.current_count = 5
        streak.longest_count = 5
        streak.last_active_date = timezone.localdate() - timedelta(days=3)
        streak.save()
        streak = touch_streak(user)
        assert streak.current_count == 1
        assert streak.longest_count == 5  # longest survives resets

    def test_practice_answer_touches_streak(self, user, question_with_options):
        question, options = question_with_options
        record_practice_answer(
            user=user, question=question, selected_answer=options[1]
        )
        assert Streak.objects.filter(user=user, current_count=1).exists()
