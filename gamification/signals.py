"""Gamification triggers — decoupled from the domain apps via signals.

- Every Point insert increments the materialized Leaderboard in the same
  transaction (O(1), not the old full-table re-SUM per insert).
- Any practice answer or submitted exam touches the daily streak.
"""

from django.db.models import F
from django.db.models.signals import post_save
from django.dispatch import receiver

from assessments.models import ExamAttempt
from progress.models import QuestionAttempt
from questions.models import Question, QuestionReview

from .models import Leaderboard, Point
from .services import (
    award_contribution_publish,
    award_contribution_submit,
    award_review_work,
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
