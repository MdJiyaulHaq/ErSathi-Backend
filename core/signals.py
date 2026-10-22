"""Core event listeners — notification producers.

Domain apps stay decoupled from Notification construction: they emit
model saves, and these receivers translate interesting events into
notifications via core.services.notify.
"""

from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Notification
from .services import notify


@receiver(post_save, sender="gamification.UserBadge")
def notify_badge_awarded(sender, instance, created, **kwargs):
    if not created:
        return
    notify(
        instance.user,
        message=f"You earned the badge: {instance.badge.name}!",
        type=Notification.NotificationType.BADGE,
    )


@receiver(post_save, sender="questions.QuestionReview")
def notify_review_decision(sender, instance, created, **kwargs):
    """Tell the author when their question passes or fails a review gate."""
    if not created:
        return
    question = instance.question
    author = question.created_by
    if not author or author == instance.reviewer:
        return
    approved = instance.decision == "approved"
    verdict = "approved" if approved else "returned for changes"
    notify(
        author,
        message=(
            f"Review {instance.step}: your question "
            f"'{question.text[:60]}' was {verdict}."
        ),
        type=Notification.NotificationType.REVIEW,
        link=f"/questions/{question.pk}",
    )
