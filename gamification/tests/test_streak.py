# Tests for the gamification app: ledger, leaderboard, streaks.

from datetime import timedelta

import pytest
from django.utils import timezone

from gamification.models import Streak
from gamification.services import touch_streak
from progress.services import record_practice_answer

pytestmark = pytest.mark.django_db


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
        record_practice_answer(user=user, question=question, selected_answer=options[1])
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
