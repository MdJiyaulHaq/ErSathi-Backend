"""Regression tests for the core app."""

from unittest.mock import Mock

import pytest

from core.models import Notification
from core.permissions import IsOwnerReadOnlyOrStaff
from core.serializers import StudentProfileSerializer
from core.services import notify
from gamification.models import Badge, UserBadge
from questions.models import QuestionReview

pytestmark = pytest.mark.django_db


class TestStudentProfileSerializer:
    """Regression: user_id was declared writable — a PATCH could re-point a
    profile at another user's account."""

    def test_user_id_is_read_only(self, student_profile):
        serializer = StudentProfileSerializer(
            student_profile, data={"user_id": 999, "bio": "hi"}, partial=True
        )
        serializer.is_valid(raise_exception=True)
        profile = serializer.save()
        assert profile.user_id == student_profile.user_id != 999
        assert profile.bio == "hi"

    def test_avatar_is_serialized(self, student_profile):
        """Avatar field is exposed (None without an upload, URL after)."""
        data = StudentProfileSerializer(student_profile).data
        assert "avatar" in data and data["avatar"] is None

        student_profile.avatar = "avatars/test.jpg"
        data = StudentProfileSerializer(student_profile).data
        assert data["avatar"].endswith("avatars/test.jpg")


class TestOwnerReadOnlyOrStaff:
    """Attempts/scores: owners read, staff manage, nobody else touches."""

    def _request(self, user, method):
        return Mock(user=user, method=method)

    def test_owner_can_read_own_object(self, user):
        obj = Mock(user=user)
        perm = IsOwnerReadOnlyOrStaff()
        assert perm.has_object_permission(self._request(user, "GET"), None, obj) is True

    def test_owner_cannot_write_own_object(self, user):
        obj = Mock(user=user)
        perm = IsOwnerReadOnlyOrStaff()
        for method in ("PATCH", "PUT", "DELETE"):
            assert (
                perm.has_object_permission(self._request(user, method), None, obj)
                is False
            )

    def test_staff_has_full_access(self, staff_user, user):
        obj = Mock(user=user)
        perm = IsOwnerReadOnlyOrStaff()
        for method in ("GET", "PATCH", "PUT", "DELETE"):
            assert (
                perm.has_object_permission(self._request(staff_user, method), None, obj)
                is True
            )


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

    def test_review_decision_notifies_author(
        self, draft_question, reviewer1, author
    ):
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

    def test_reviewer_does_not_notify_themselves(
        self, draft_question, reviewer1
    ):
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
        assert (
            Notification.objects.filter(user=user, is_read=False).count() == 0
        )

    def test_users_cannot_create_notifications(self, api, user):
        api.force_authenticate(user)
        response = api.post("/api/v1/notifications/", {"message": "hack"})
        # POST to collection isn't routed to mark-read actions → 405
        assert response.status_code in (403, 405)


class TestPurgeNotifications:
    """Scheduled retention: old READ notifications are purged; unread
    ones are always kept."""

    def _old_read(self, user, days=100):
        from django.utils import timezone
        from datetime import timedelta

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
        Notification.objects.filter(pk=unread.pk).update(
            created_at=old.created_at
        )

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
