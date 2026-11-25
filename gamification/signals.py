"""Gamification triggers — decoupled from the domain apps via signals.

- Every Point insert increments the materialized Leaderboard in the same
  transaction (O(1), not the old full-table re-SUM per insert).
- Any practice answer or submitted exam touches the daily streak.
"""

from django.db.models import F
from django.db.models.signals import post_save
from django.dispatch import receiver

from assessments.models import ExamAttempt
from core.models import RoleApplication
from engagement.models import FlaggedItem
from progress.models import PracticeSession, QuestionAttempt
from questions.models import Question, QuestionReview
from study_materials.models import StudyMaterial

from .models import Leaderboard, Point
from .services import (
    award_contribution_publish,
    award_contribution_submit,
    award_exam_completed,
    award_flag_confirmed,
    award_material_publish,
    award_practice_session,
    award_review_work,
    award_role_approved,
    current_period_keys,
    touch_streak,
)


@receiver(post_save, sender=Point)
def update_leaderboard(sender, instance, created, **kwargs):
    """Increment every active period bucket for this user — all-time,
    current ISO week, and current month — atomically per row."""
    if not created:
        return
    for period, period_key in current_period_keys(instance.created_at.date()):
        Leaderboard.objects.get_or_create(
            user=instance.user, period=period, period_key=period_key
        )
        Leaderboard.objects.filter(
            user=instance.user, period=period, period_key=period_key
        ).update(total_points=F("total_points") + instance.value)

    # Invalidate activity heatmap cache for this user
    from django.core.cache import cache

    # Clear all cached heatmap variants for this user (different day ranges)
    for days in [30, 90, 365]:
        cache.delete(f"activity_heatmap:{instance.user.id}:{days}")


@receiver(post_save, sender=QuestionAttempt)
def touch_streak_on_practice(sender, instance, created, **kwargs):
    if created:
        touch_streak(instance.user)


@receiver(post_save, sender=Question)
def reward_question_submit(sender, instance, **kwargs):
    """draft -> in_review is the only path into that status, so seeing
    IN_REVIEW on a save means the author just submitted."""
    if instance.status == Question.Status.IN_REVIEW:
        award_contribution_submit(instance)


@receiver(post_save, sender=QuestionReview)
def reward_question_review(sender, instance, created, **kwargs):
    """Every completed review pays the reviewer. An APPROVED decision
    also publishes the question — that pays the author + badge."""
    if not created:
        return
    award_review_work(instance)
    if instance.decision == QuestionReview.Decision.APPROVED:
        award_contribution_publish(instance)


@receiver(post_save, sender=ExamAttempt)
def touch_streak_on_exam_submit(sender, instance, created, **kwargs):
    if not created and instance.status == ExamAttempt.Status.COMPLETED:
        touch_streak(instance.user)
        award_exam_completed(instance)


@receiver(post_save, sender=PracticeSession)
def reward_practice_complete(sender, instance, **kwargs):
    """A completed sitting pays +2 per correct answer. The sourced
    unique makes re-saves of the finished session no-ops — so there's
    no need to gate on the in_progress -> completed transition."""
    if instance.status == PracticeSession.Status.COMPLETED:
        award_practice_session(instance)


@receiver(post_save, sender=FlaggedItem)
def reward_flag_confirmed(sender, instance, **kwargs):
    """RESOLVED = the report proved correct. Dismissed earns nothing —
    users can't farm points by spamming flags."""
    if instance.status == FlaggedItem.Status.RESOLVED:
        award_flag_confirmed(instance)


@receiver(post_save, sender=StudyMaterial)
def reward_material_publish(sender, instance, created, **kwargs):
    if created:
        award_material_publish(instance)


@receiver(post_save, sender=RoleApplication)
def reward_role_approved(sender, instance, **kwargs):
    """One-time bonus on approval. The sourced unique guards against
    any later re-save of the application row."""
    if instance.status == RoleApplication.Status.APPROVED:
        award_role_approved(instance)
