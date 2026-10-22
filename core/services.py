"""Core services — shared utilities other apps call.

`notify` is the single entry point for creating notifications so domain
apps (gamification, questions, assessments) never construct Notification
rows directly — they depend on this stable signature instead.
"""

from .models import Notification


def notify(user, *, message, type=Notification.NotificationType.SYSTEM, link=None):
    """Create a notification for `user` and return it.

    Producers: gamification (badges, streak milestones), questions
    (review decisions), assessments (exam lifecycle), or admin-side
    announcements created directly via the API/admin.
    """
    return Notification.objects.create(
        user=user,
        type=type,
        message=message,
        link=link or None,
    )
