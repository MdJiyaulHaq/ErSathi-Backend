"""Gamification services — explicit entry points for awarding points
and touching streaks. Triggers live in gamification.signals so progress
and assessments stay decoupled from gamification."""

from django.contrib.contenttypes.models import ContentType

from .models import Point, Streak


def award_points(
    *,
    user,
    value,
    reason="",
    type=Point.PointType.SYSTEM,
    source_obj=None,
):
    """Append to the points ledger with optional provenance.

    The Leaderboard increments automatically (see signals).
    """
    point = Point(user=user, value=value, reason=reason, type=type)
    if source_obj is not None:
        point.content_type = ContentType.objects.get_for_model(source_obj)
        point.object_id = source_obj.pk
    point.save()
    return point


def touch_streak(user):
    """Record today's activity; extend or reset the streak accordingly."""
    from datetime import timedelta

    from django.utils import timezone

    today = timezone.localdate()
    streak, _ = Streak.objects.get_or_create(user=user)
    if streak.last_active_date == today:
        return streak
    if streak.last_active_date == today - timedelta(days=1):
        streak.current_count += 1
    else:
        streak.current_count = 1
    streak.last_active_date = today
    streak.longest_count = max(streak.longest_count, streak.current_count)
    streak.save()
    return streak
