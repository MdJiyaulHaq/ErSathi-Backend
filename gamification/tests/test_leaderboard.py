# Tests for the gamification app: ledger, leaderboard, streaks.


import pytest

from gamification.models import Leaderboard
from gamification.services import award_points

pytestmark = pytest.mark.django_db


class TestLeaderboard:
    """Regression: the old signal re-SUMmed the entire ledger on every
    Point insert (O(n) per award). Now each insert is an O(1) increment
    into all-time, weekly, and monthly buckets."""

    def test_award_increments_total(self, user):
        award_points(user=user, value=10)
        award_points(user=user, value=15)
        board = Leaderboard.objects.get(
            user=user, period=Leaderboard.Period.ALL_TIME, period_key="all"
        )
        assert board.total_points == 25

    def test_award_fills_all_period_buckets(self, user):
        award_points(user=user, value=10)
        buckets = Leaderboard.objects.filter(user=user).values_list("period", flat=True)
        assert set(buckets) == {"all_time", "weekly", "monthly"}
        assert all(
            entry.total_points == 10 for entry in Leaderboard.objects.filter(user=user)
        )

    def test_leaderboard_only_grows_on_creation(self, user):
        point = award_points(user=user, value=10)
        point.save()  # an update must not double-count
        assert (
            Leaderboard.objects.get(
                user=user, period=Leaderboard.Period.ALL_TIME, period_key="all"
            ).total_points
            == 10
        )
