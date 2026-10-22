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

from .models import Leaderboard, Point
from .services import touch_streak


@receiver(post_save, sender=Point)
def update_leaderboard(sender, instance, created, **kwargs):
    if created:
        Leaderboard.objects.get_or_create(user=instance.user)
        Leaderboard.objects.filter(user=instance.user).update(
            total_points=F("total_points") + instance.value
        )


@receiver(post_save, sender=QuestionAttempt)
def touch_streak_on_practice(sender, instance, created, **kwargs):
    if created:
        touch_streak(instance.user)


@receiver(post_save, sender=ExamAttempt)
def touch_streak_on_exam_submit(sender, instance, created, **kwargs):
    if not created and instance.status == ExamAttempt.Status.COMPLETED:
        touch_streak(instance.user)
