"""Gamification services — explicit entry points for awarding points
and touching streaks. Triggers live in gamification.signals so progress
and assessments stay decoupled from gamification."""

from questions.models import Question, QuestionReview

from .models import Badge, Leaderboard, Point, Streak, UserBadge

# Model -> Point FK for provenance. Adding a new award source means
# adding a nullable FK on Point and one entry here — explicit and
# referentially safe, unlike the old content-type indirection.
_SOURCE_FKS = {Question: "question", QuestionReview: "question_review"}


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

    Source-linked awards are idempotent — the per-source unique
    constraints make (user, type, source) one-time, so calling twice
    for the same action returns the existing row instead of 500ing
    or double-awarding. Source-less system points append freely.

    The Leaderboard increments automatically (see signals).
    """
    if source_obj is not None:
        for model, field in _SOURCE_FKS.items():
            if isinstance(source_obj, model):
                point, _ = Point.objects.get_or_create(
                    user=user,
                    type=type,
                    **{field: source_obj},
                    defaults={"value": value, "reason": reason},
                )
                return point
        raise TypeError(
            f"award_points: unsupported source type "
            f"{type(source_obj).__name__} — add a source_* FK on Point."
        )
    return Point.objects.create(user=user, value=value, reason=reason, type=type)


# --- Question-contribution rewards -------------------------------------
# Submit = effort acknowledged; publish = verified contribution.
# Points are source-linked so they are one-time per object — a question
# resubmitted after rejection does not award submit points twice.
CONTRIBUTION_BADGE_NAME = "Contributor"
SUBMIT_POINTS = 5
PUBLISH_POINTS = 20
REVIEW_POINTS = 20


def award_contribution_submit(question):
    """Points for sending a draft into review.

    Sourced to the Question — one-time per question regardless of how
    many times it re-enters review after rejections.
    """
    if not question.created_by_id:
        return None
    return award_points(
        user=question.created_by,
        value=SUBMIT_POINTS,
        reason="Question submitted for review",
        type=Point.PointType.CONTRIBUTION,
        source_obj=question,
    )


def award_contribution_publish(review):
    """Points + Contributor badge when a question is approved.

    Sourced to the QuestionReview row — every publish event awards
    once (a question rejected, fixed, and re-published earns again).
    """
    question = review.question
    author = question.created_by
    if not author:
        return None
    point = award_points(
        user=author,
        value=PUBLISH_POINTS,
        reason="Question approved and published",
        type=Point.PointType.CONTRIBUTION,
        source_obj=review,
    )
    # The reviewer's verified work counts too — same points as the
    # author. Sourced to the same review row; the per-(user, type,
    # question_review) unique keeps author/reviewer awards distinct.
    # (Self-review is impossible — record_review guards it.)
    if review.reviewer_id:
        award_points(
            user=review.reviewer,
            value=REVIEW_POINTS,
            reason="Question approved in review",
            type=Point.PointType.CONTRIBUTION,
            source_obj=review,
        )
    # The Contributor badge marks their first verified contribution;
    # unique_together makes repeat awards no-ops. The badge-earned
    # notification fires from core.signals on UserBadge insert.
    badge, _ = Badge.objects.get_or_create(
        name=CONTRIBUTION_BADGE_NAME,
        defaults={
            "description": "Had a question published in the bank",
        },
    )
    UserBadge.objects.get_or_create(user=author, badge=badge)
    return point


def award_review_work(review):
    """Points for completing a review — approval or rejection alike.

    A rejection costs MORE work than an approval (verify the answer,
    then write the required remark), so both decisions pay the same.
    Sourced to the review row — one-time per review. (Self-review is
    impossible — record_review guards it.)
    """
    if not review.reviewer_id:
        return None
    return award_points(
        user=review.reviewer,
        value=REVIEW_POINTS,
        reason=f"Question {review.decision} in review",
        type=Point.PointType.CONTRIBUTION,
        source_obj=review,
    )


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
            message=(f"{streak.current_count}-day streak — keep it going!"),
            type=Notification.NotificationType.STREAK,
        )
    return streak
