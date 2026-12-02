# Tests for the gamification app: ledger, leaderboard, streaks.


import pytest

from gamification.models import Point
from gamification.services import award_points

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
        assert point.question == question
