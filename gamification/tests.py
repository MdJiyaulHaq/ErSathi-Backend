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
        buckets = Leaderboard.objects.filter(user=user).values_list(
            "period", flat=True
        )
        assert set(buckets) == {"all_time", "weekly", "monthly"}
        assert all(
            entry.total_points == 10
            for entry in Leaderboard.objects.filter(user=user)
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

    def test_milestone_notifies_user(self, user):
        """Reaching a 7-day streak pings the user — retention nudge."""
        from core.models import Notification

        touch_streak(user)
        streak = Streak.objects.get(user=user)
        streak.current_count = 6
        streak.longest_count = 6
        streak.last_active_date = timezone.localdate() - timedelta(days=1)
        streak.save()

        touch_streak(user)
        n = Notification.objects.get(user=user)
        assert n.type == Notification.NotificationType.STREAK
        assert "7-day" in n.message

    def test_non_milestone_does_not_notify(self, user):
        from core.models import Notification

        touch_streak(user)  # day 1 — not a milestone
        assert Notification.objects.filter(user=user).count() == 0


class TestContributionRewards:
    """Contributors earn points on submit and points + badge on publish."""

    def test_submit_awards_points(self, draft_question, author):
        draft_question.submit_for_review()
        point = Point.objects.get(
            user=author, type=Point.PointType.CONTRIBUTION
        )
        assert point.value == 5
        assert point.content_type.model == "question"
        assert point.object_id == draft_question.pk

    def test_publish_awards_points_and_badge(
        self, draft_question, author, reviewer1
    ):
        from gamification.models import Badge, UserBadge

        draft_question.submit_for_review()
        draft_question.record_review(
            reviewer=reviewer1, decision="approved"
        )
        assert (
            Point.objects.filter(
                user=author, type=Point.PointType.CONTRIBUTION
            ).count()
            == 2  # submit + publish
        )
        badge = Badge.objects.get(name="Contributor")
        assert UserBadge.objects.filter(user=author, badge=badge).exists()

    def test_resubmit_does_not_double_award(
        self, draft_question, author, reviewer1
    ):
        draft_question.submit_for_review()
        draft_question.record_review(
            reviewer=reviewer1, decision="rejected", comment="fix it"
        )
        draft_question.submit_for_review()  # resubmit after rejection
        assert (
            Point.objects.filter(
                user=author,
                type=Point.PointType.CONTRIBUTION,
                content_type__model="question",
            ).count()
            == 1  # still just the first submit
        )

    def test_rejection_awards_no_publish_points(
        self, draft_question, author, reviewer1
    ):
        draft_question.submit_for_review()
        draft_question.record_review(
            reviewer=reviewer1, decision="rejected", comment="wrong"
        )
        assert not Point.objects.filter(
            user=author,
            type=Point.PointType.CONTRIBUTION,
            content_type__model="questionreview",
        ).exists()
