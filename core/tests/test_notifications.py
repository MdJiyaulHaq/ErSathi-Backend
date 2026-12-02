"""Regression tests for the core app."""

import pytest

from core.models import Notification
from core.services import notify
from gamification.models import Badge, UserBadge
from questions.models import QuestionReview

pytestmark = pytest.mark.django_db


class TestNotifications:
    """The notification inbox: service entry point, signal producers,
    and the owner-scoped API."""

    def test_notify_service_creates_notification(self, user):
        n = notify(user, message="hello", type=Notification.NotificationType.SYSTEM)
        assert n.user == user
        assert n.is_read is False
        assert Notification.objects.filter(user=user).count() == 1

    def test_badge_award_notifies_user(self, user):
        badge = Badge.objects.create(name="First Steps", icon="x.png")
        UserBadge.objects.create(user=user, badge=badge)
        n = Notification.objects.get(user=user)
        assert n.type == Notification.NotificationType.BADGE
        assert "First Steps" in n.message

    def test_review_decision_notifies_author(self, draft_question, reviewer1, author):
        draft_question.submit_for_review()
        draft_question.record_review(
            reviewer=reviewer1,
            decision=QuestionReview.Decision.APPROVED,
        )
        # The approval may also award the Contributor badge (a second
        # notification) — assert on the review one specifically.
        n = Notification.objects.get(
            user=author, type=Notification.NotificationType.REVIEW
        )
        assert "approved" in n.message

    def test_reviewer_does_not_notify_themselves(self, draft_question, reviewer1):
        # record_review() blocks author==reviewer upstream; create the
        # row directly to exercise the signal's defensive guard.
        draft_question.created_by = reviewer1
        draft_question.save()
        QuestionReview.objects.create(
            question=draft_question,
            reviewer=reviewer1,
            step=1,
            decision=QuestionReview.Decision.REJECTED,
        )
        assert Notification.objects.filter(user=reviewer1).count() == 0

    def test_inbox_is_owner_scoped(self, api, user, staff_user):
        notify(user, message="mine")
        notify(staff_user, message="theirs")

        api.force_authenticate(user)
        response = api.get("/api/v1/notifications/")
        assert response.status_code == 200
        messages = {row["message"] for row in response.data["results"]}
        assert messages == {"mine"}

    def test_mark_read_and_unread_count(self, api, user):
        a = notify(user, message="a")
        notify(user, message="b")
        api.force_authenticate(user)

        response = api.get("/api/v1/notifications/unread_count/")
        assert response.data["unread"] == 2

        response = api.post(f"/api/v1/notifications/{a.pk}/mark_read/")
        assert response.status_code == 200
        a.refresh_from_db()
        assert a.is_read is True
        assert a.read_at is not None

        response = api.post("/api/v1/notifications/mark_all_read/")
        assert response.status_code == 200
        assert response.data["marked_read"] == 1
        assert Notification.objects.filter(user=user, is_read=False).count() == 0

    def test_privileged_inbox_stays_self_scoped(self, api, user, staff_user):
        """is_privileged unscopes browse endpoints, but the inbox is
        personal — a CM must never see (or mass-read) other users'
        notifications."""
        notify(staff_user, message="mine")
        notify(user, message="not mine")

        api.force_authenticate(staff_user)
        assert api.get("/api/v1/notifications/unread_count/").data["unread"] == 1

        response = api.post("/api/v1/notifications/mark_all_read/")
        assert response.data["marked_read"] == 1
        # The other user's unread survives — the sweep was self-scoped.
        assert Notification.objects.filter(user=user, is_read=False).count() == 1

    def test_users_cannot_create_notifications(self, api, user):
        api.force_authenticate(user)
        response = api.post("/api/v1/notifications/", {"message": "hack"})
        # POST to collection isn't routed to mark-read actions → 405
        assert response.status_code in (403, 405)


class TestPurgeNotifications:
    """Scheduled retention: old READ notifications are purged; unread
    ones are always kept."""

    def _old_read(self, user, days=100):
        from datetime import timedelta

        from django.utils import timezone

        n = notify(user, message="old read")
        Notification.objects.filter(pk=n.pk).update(
            is_read=True,
            created_at=timezone.now() - timedelta(days=days),
        )
        return n

    def test_purges_old_read_keeps_recent_and_unread(self, user):
        from django.core.management import call_command

        old = self._old_read(user)
        recent_read = notify(user, message="recent")
        Notification.objects.filter(pk=recent_read.pk).update(is_read=True)
        unread = notify(user, message="unread")
        Notification.objects.filter(pk=unread.pk).update(created_at=old.created_at)

        call_command("purge_notifications")
        remaining = set(
            Notification.objects.filter(user=user).values_list("id", flat=True)
        )
        assert old.id not in remaining
        assert recent_read.id in remaining
        assert unread.id in remaining  # unread survives regardless of age

    def test_dry_run_deletes_nothing(self, user, capsys):
        from django.core.management import call_command

        self._old_read(user)
        call_command("purge_notifications", "--dry-run")
        assert Notification.objects.filter(user=user).count() == 1
        assert "Would delete 1" in capsys.readouterr().out
