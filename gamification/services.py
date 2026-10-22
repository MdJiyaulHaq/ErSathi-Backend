"""Gamification services — explicit entry points for awarding points
and touching streaks. Triggers live in gamification.signals so progress
and assessments stay decoupled from gamification."""

from django.contrib.contenttypes.models import ContentType

from .models import Leaderboard, Point, Streak


def current_period_keys(when=None):
    """The (period, period_key) buckets a point belongs to right now.

    All-time is a single bucket; weekly uses ISO year-week
    (``2026-W43``), monthly uses year-month (``2026-10``). Old buckets
    simply stop receiving increments — natural period resets.
    """
    from django.utils import timezone

    when = when or timezone.localdate()
    iso_year, iso_week, _ = when.isocalendar()
    return (
        (Leaderboard.Period.ALL_TIME, "all"),
        (Leaderboard.Period.WEEKLY, f"{iso_year}-W{iso_week:02d}"),
        (Leaderboard.Period.MONTHLY, f"{when:%Y-%m}"),
    )


def award_points(
    *,
    user,
    value,
    reason="",
    type=Point.PointType.SYSTEM,
    source_obj=None,
):
    """Append to the points ledger with optional provenance.

    Source-linked awards are idempotent — the uniq_point_per_source
    constraint makes (user, type, source) one-time, so calling twice
    for the same action returns the existing row instead of 500ing
    or double-awarding. Source-less system points append freely.

    The Leaderboard increments automatically (see signals).
    """
    if source_obj is not None:
        point, _ = Point.objects.get_or_create(
            user=user,
            type=type,
            content_type=ContentType.objects.get_for_model(source_obj),
            object_id=source_obj.pk,
            defaults={"value": value, "reason": reason},
        )
        return point
    return Point.objects.create(user=user, value=value, reason=reason, type=type)


STREAK_MILESTONES = (7, 30, 100, 365)


def touch_streak(user):
    """Record today's activity; extend or reset the streak accordingly.

    Crossing a milestone (7/30/100/365 days) notifies the user — a
    Duolingo-style retention nudge.
    """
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

    if streak.current_count in STREAK_MILESTONES:
        from core.models import Notification
        from core.services import notify

        notify(
            user,
            message=(
                f"{streak.current_count}-day streak — keep it going!"
            ),
            type=Notification.NotificationType.STREAK,
        )
    return streak
