"""Gamification services — explicit entry points for awarding points
and touching streaks. Triggers live in gamification.signals so progress
and assessments stay decoupled from gamification."""

from assessments.models import ExamAttempt
from core.models import RoleApplication
from engagement.models import FlaggedItem
from progress.models import PracticeSession
from questions.models import Question, QuestionReview
from study_materials.models import StudyMaterial

from .models import Badge, Leaderboard, Point, Streak, UserBadge

# Model -> Point FK for provenance. Adding a new award source means
# adding a nullable FK on Point and one entry here — explicit and
# referentially safe, unlike the old content-type indirection.
_SOURCE_FKS = {
    Question: "question",
    QuestionReview: "question_review",
    FlaggedItem: "flagged_item",
    StudyMaterial: "study_material",
    ExamAttempt: "exam_attempt",
    PracticeSession: "practice_session",
    RoleApplication: "role_application",
}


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
REVIEWER_BADGE_NAME = "Reviewer"
REVIEWER_BADGE_THRESHOLD = 10
FLAG_POINTS = 10
MATERIAL_POINTS = 20
ROLE_APPROVAL_POINTS = 20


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
    point = award_points(
        user=review.reviewer,
        value=REVIEW_POINTS,
        reason=f"Question {review.decision} in review",
        type=Point.PointType.CONTRIBUTION,
        source_obj=review,
    )
    # Reviewer milestone badge — counts ALL their completed reviews;
    # unique_together on UserBadge makes repeat crossings no-ops.
    reviewed = QuestionReview.objects.filter(reviewer=review.reviewer).count()
    if reviewed >= REVIEWER_BADGE_THRESHOLD:
        badge, _ = Badge.objects.get_or_create(
            name=REVIEWER_BADGE_NAME,
            defaults={
                "description": (
                    f"Reviewed {REVIEWER_BADGE_THRESHOLD} " "question submissions"
                ),
            },
        )
        UserBadge.objects.get_or_create(user=review.reviewer, badge=badge)
    return point


def award_flag_confirmed(flag):
    """Points when a flag is resolved — the report proved correct.

    Dismissed flags earn nothing; a RESOLVED flag means the content
    bug was real. Sourced to the FlaggedItem — one-time per flag.
    """
    if not flag.user_id:
        return None
    return award_points(
        user=flag.user,
        value=FLAG_POINTS,
        reason="Report confirmed — flag was correct",
        type=Point.PointType.CONTRIBUTION,
        source_obj=flag,
    )


def award_material_publish(material):
    """Points for publishing a study material (CM-created)."""
    if not material.created_by_id:
        return None
    return award_points(
        user=material.created_by,
        value=MATERIAL_POINTS,
        reason="Study material published",
        type=Point.PointType.CONTRIBUTION,
        source_obj=material,
    )


def award_role_approved(application):
    """One-time bonus when a contributor/CM application is approved."""
    if not application.user_id:
        return None
    return award_points(
        user=application.user,
        value=ROLE_APPROVAL_POINTS,
        reason=f"{application.get_target_role_display()} role approved",
        type=Point.PointType.BONUS,
        source_obj=application,
    )


# --- Study-side rewards --------------------------------------------------
CORRECT_ANSWER_POINTS = 2
EXAM_POINTS = 25
STREAK_POINTS = {7: 10, 30: 50, 100: 100, 365: 500}


def award_practice_session(session):
    """Points when a practice session completes — +2 per correct answer.

    One Point row per session, sourced to the PracticeSession so it's
    one-time even if the session object saves again after completion.
    """
    correct = session.attempts.filter(is_correct=True).count()
    if correct == 0 or not session.user_id:
        return None
    return award_points(
        user=session.user,
        value=correct * CORRECT_ANSWER_POINTS,
        reason=f"Practice session — {correct} correct",
        type=Point.PointType.PRACTICE,
        source_obj=session,
    )


def award_exam_completed(attempt):
    """Flat bonus on exam completion — sourced to the attempt row."""
    if not attempt.user_id:
        return None
    return award_points(
        user=attempt.user,
        value=EXAM_POINTS,
        reason="Exam completed",
        type=Point.PointType.EXAM,
        source_obj=attempt,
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

        # Milestone points — (user, type, reason) unique makes a
        # double-fired milestone award a no-op, not a crash.
        Point.objects.get_or_create(
            user=user,
            type=Point.PointType.BONUS,
            reason=f"{streak.current_count}-day streak",
            defaults={"value": STREAK_POINTS[streak.current_count]},
        )
        notify(
            user,
            message=(f"{streak.current_count}-day streak — keep it going!"),
            type=Notification.NotificationType.STREAK,
        )
    return streak
