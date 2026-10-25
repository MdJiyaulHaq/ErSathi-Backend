"""Regression tests for the core app."""

from unittest.mock import Mock

import pytest
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.core.exceptions import ValidationError
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework_simplejwt.tokens import RefreshToken

from core.contribution_limits import (
    contribution_cap,
    contributions_today,
    enforce_contribution_cap,
    enforce_review_cap,
    is_verified_contributor,
    review_cap,
)
from core.models import Notification, RoleApplication
from core.permissions import CONTRIBUTOR_GROUP, IsOwnerReadOnlyOrStaff, user_in_groups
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


class TestRoleApplication:
    """Student → instant Contributor → verified → Content Manager.

    Instant grant at apply time; staff approve/reject through decide()
    with notifications and group side effects.
    """

    @pytest.fixture
    def pending_app(self, user):
        return RoleApplication.apply(user, RoleApplication.TargetRole.CONTRIBUTOR)

    def test_contributor_apply_grants_instant_access(self, user):
        app = RoleApplication.apply(user, RoleApplication.TargetRole.CONTRIBUTOR)
        assert app.status == RoleApplication.Status.PENDING
        user.refresh_from_db()
        assert user_in_groups(user, CONTRIBUTOR_GROUP)
        assert user.is_staff is True

    def test_duplicate_pending_apply_blocked(self, pending_app, user):
        with pytest.raises(ValidationError):
            RoleApplication.apply(user, RoleApplication.TargetRole.CONTRIBUTOR)

    def test_already_contributor_blocked(self, pending_app, staff_user):
        pending_app.decide(staff_user, approve=True)
        with pytest.raises(ValidationError):
            RoleApplication.apply(
                pending_app.user, RoleApplication.TargetRole.CONTRIBUTOR
            )

    def test_privileged_user_cannot_apply(self, staff_user):
        with pytest.raises(ValidationError):
            RoleApplication.apply(staff_user, RoleApplication.TargetRole.CONTRIBUTOR)

    def test_profile_required_to_apply(self, bare_user):
        """Same invariant as the API onboarding gate — complete
        onboarding before applying for roles."""
        with pytest.raises(ValidationError):
            RoleApplication.apply(bare_user, RoleApplication.TargetRole.CONTRIBUTOR)

    def test_cm_requires_verified_contributor(self, pending_app, user):
        with pytest.raises(ValidationError):
            RoleApplication.apply(user, RoleApplication.TargetRole.CONTENT_MANAGER)

    def test_cm_request_allowed_after_verification(self, pending_app, user, staff_user):
        pending_app.decide(staff_user, approve=True)
        cm = RoleApplication.apply(user, RoleApplication.TargetRole.CONTENT_MANAGER)
        assert cm.status == RoleApplication.Status.PENDING

    def test_approve_contributor_marks_verified(self, pending_app, user, staff_user):
        pending_app.decide(staff_user, approve=True)
        assert is_verified_contributor(user)
        assert contribution_cap(user) == 20
        assert Notification.objects.filter(
            user=user, message__icontains="contributor"
        ).exists()

    def test_group_removal_demotes_verified(self, pending_app, user, staff_user):
        """Admin removing the user's groups demotes them even though
        the approved application stays on record — verified is a
        tier of contributor, not a standalone state. The status API
        must not report verified-but-not-contributor."""
        pending_app.decide(staff_user, approve=True)
        assert is_verified_contributor(user)
        user.groups.clear()
        assert not is_verified_contributor(user)
        with pytest.raises(ValidationError):
            RoleApplication.apply(user, RoleApplication.TargetRole.CONTENT_MANAGER)

    def test_reapplication_suspends_verified_tier(self, pending_app, user, staff_user):
        """Demotion + re-application puts the user back at the
        unverified cap — the *latest* application decides the tier,
        not any historical approval. Otherwise a pending applicant
        keeps the 20/day cap while the UI shows 'pending'."""
        pending_app.decide(staff_user, approve=True)
        assert is_verified_contributor(user)

        # Demote by removing the group; the old approval stays on
        # record (see test_group_removal_demotes_verified).
        user.groups.clear()

        reapp = RoleApplication.apply(user, RoleApplication.TargetRole.CONTRIBUTOR)
        assert reapp.status == RoleApplication.Status.PENDING
        assert not is_verified_contributor(user)
        assert contribution_cap(user) == 10
        # Pending review must also gate Content Manager requests.
        with pytest.raises(ValidationError):
            RoleApplication.apply(user, RoleApplication.TargetRole.CONTENT_MANAGER)

        reapp.decide(staff_user, approve=True)
        assert is_verified_contributor(user)
        assert contribution_cap(user) == 20

    def test_approve_cm_grants_group(self, pending_app, user, staff_user):
        pending_app.decide(staff_user, approve=True)
        cm = RoleApplication.apply(user, RoleApplication.TargetRole.CONTENT_MANAGER)
        cm.decide(staff_user, approve=True)
        assert user_in_groups(user, "Content Managers")

    def test_reject_revokes_grant_and_staff(self, pending_app, user, staff_user):
        pending_app.decide(staff_user, approve=False, note="Low effort.")
        user.refresh_from_db()
        assert not user_in_groups(user, CONTRIBUTOR_GROUP)
        assert user.is_staff is False
        assert pending_app.decision_note == "Low effort."
        assert Notification.objects.filter(
            user=user, message__icontains="declined"
        ).exists()

    def test_reject_requires_note(self, pending_app, staff_user):
        with pytest.raises(ValidationError):
            pending_app.decide(staff_user, approve=False, note="")

    def test_decided_app_cannot_be_decided_again(self, pending_app, staff_user):
        pending_app.decide(staff_user, approve=True)
        with pytest.raises(ValidationError):
            pending_app.decide(staff_user, approve=True)


class TestContributionLimits:
    """Daily caps by tier — contribution and review."""

    def test_cap_tiers(self, user, staff_user, chapter):
        # plain student cannot contribute
        assert contribution_cap(user) == 0
        # unverified contributor → 10
        app = RoleApplication.apply(user, RoleApplication.TargetRole.CONTRIBUTOR)
        assert contribution_cap(user) == 10
        # verified → 20
        app.decide(staff_user, approve=True)
        assert contribution_cap(user) == 20
        # privileged → unlimited
        assert contribution_cap(staff_user) is None

    def test_review_cap_tiers(self, user, staff_user):
        assert review_cap(staff_user) == 30
        assert review_cap(user) is None

    def test_contributions_today_counts_rows(self, user, staff_user, chapter):
        RoleApplication.apply(user, RoleApplication.TargetRole.CONTRIBUTOR)
        assert contributions_today(user) == 0
        for i in range(3):
            chapter.questions.create(created_by=user, text=f"q{i}", marks=1)
        assert contributions_today(user) == 3

    def test_enforce_raises_at_cap(self, user, staff_user, chapter):
        RoleApplication.apply(user, RoleApplication.TargetRole.CONTRIBUTOR)
        for i in range(10):
            chapter.questions.create(created_by=user, text=f"q{i}", marks=1)
        with pytest.raises(ValidationError):
            enforce_contribution_cap(user)

    def test_privileged_never_capped(self, staff_user):
        enforce_contribution_cap(staff_user)  # must not raise
        enforce_review_cap(staff_user)


class TestOnboardingGate:
    """Profile-less accounts (skipped registration before the gate
    existed) must get an explicit 400 needs_onboarding on every
    program-scoped endpoint — never silent unscoped data."""

    def test_practice_requires_profile(self, api, bare_user):
        api.force_authenticate(bare_user)
        r = api.get("/api/v1/questions/practice/")
        assert r.status_code == 400
        assert r.json()["code"] == "needs_onboarding"

    def test_exam_list_requires_profile(self, api, bare_user):
        api.force_authenticate(bare_user)
        r = api.get("/api/v1/assessments/exams/")
        assert r.status_code == 400
        assert r.json()["code"] == "needs_onboarding"

    def test_session_create_requires_profile(self, api, bare_user):
        api.force_authenticate(bare_user)
        r = api.post("/api/v1/progress/practice-sessions/", {})
        assert r.status_code == 400
        assert r.json()["code"] == "needs_onboarding"

    def test_onboarded_student_passes(self, api, user):
        api.force_authenticate(user)
        r = api.get("/api/v1/questions/practice/?count=2")
        assert r.status_code == 200

    def test_privileged_passes_without_profile(self, api, staff_user):
        """Staff preview the full bank — they carry no profile."""
        api.force_authenticate(staff_user)
        r = api.get("/api/v1/questions/practice/?count=2")
        assert r.status_code == 200


class TestAdminBridge:
    """JWT → session bridge into /admin/ — the Contribute button's
    landing. Token in query is consumed once into a session cookie."""

    def test_staff_token_bridges_to_admin(self, client, staff_user):
        token = str(RefreshToken.for_user(staff_user).access_token)
        r = client.get(
            "/api/v1/auth/admin-bridge/",
            {"token": token, "next": "/admin/questions/question/"},
        )
        assert r.status_code == 302
        assert r.url == "/admin/questions/question/"
        # Session was created — follow-up admin request sees the user.
        assert client.session["_auth_user_id"] == str(staff_user.pk)

    def test_student_token_rejected(self, client, user):
        token = str(RefreshToken.for_user(user).access_token)
        r = client.get("/api/v1/auth/admin-bridge/", {"token": token})
        assert r.status_code == 403

    def test_garbage_token_rejected(self, client):
        r = client.get("/api/v1/auth/admin-bridge/", {"token": "not-a-jwt"})
        assert r.status_code == 403

    def test_next_outside_admin_rejected(self, client, staff_user):
        token = str(RefreshToken.for_user(staff_user).access_token)
        r = client.get(
            "/api/v1/auth/admin-bridge/",
            {"token": token, "next": "https://evil.example/"},
        )
        assert r.status_code == 400


class TestProfileCompletenessGate:
    """Role applications require a COMPLETE profile — the same identity
    bar for both staff-facing roles since both get admin access."""

    def test_missing_fields_block_apply(self, user):
        user.student_profile.phone = ""
        user.student_profile.save(update_fields=["phone"])

        with pytest.raises(ValidationError) as exc:
            RoleApplication.apply(user, RoleApplication.TargetRole.CONTRIBUTOR)

        assert "phone" in str(exc.value).lower()

    def test_error_names_every_missing_field(self, user):
        user.student_profile.first_name = ""
        user.student_profile.university = ""
        user.student_profile.save(update_fields=["first_name", "university"])

        with pytest.raises(ValidationError) as exc:
            RoleApplication.apply(user, RoleApplication.TargetRole.CONTRIBUTOR)

        message = str(exc.value).lower()
        assert "first name" in message
        assert "university" in message
        # Present fields aren't listed.
        assert "phone" not in message

    def test_me_reports_missing_fields(self, api, user):
        user.student_profile.phone = ""
        user.student_profile.save(update_fields=["phone"])
        api.force_authenticate(user=user)

        r = api.get("/api/v1/role-applications/me/")

        assert r.status_code == 200
        assert r.data["profile"]["complete"] is False
        assert r.data["profile"]["missing"] == ["Phone"]

    def test_me_reports_complete_profile(self, api, user):
        api.force_authenticate(user=user)

        r = api.get("/api/v1/role-applications/me/")

        assert r.data["profile"] == {"complete": True, "missing": []}

    def test_profile_required_still_blocks(self, bare_user):
        with pytest.raises(ValidationError):
            RoleApplication.apply(bare_user, RoleApplication.TargetRole.CONTRIBUTOR)


class TestPasswordReset:
    """Djoser reset flow — request is enumeration-safe; confirm is
    token-gated, single-use, and invalidates the old password."""

    def _uid_token(self, user):
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)
        return uid, token

    def _confirm(self, api, uid, token, password="newpass123"):
        return api.post(
            "/api/v1/auth/users/reset_password_confirm/",
            {
                "uid": uid,
                "token": token,
                "new_password": password,
                "re_new_password": password,
            },
        )

    def test_reset_request_sends_email(self, api, user):
        res = api.post("/api/v1/auth/users/reset_password/", {"email": user.email})
        assert res.status_code == 204
        assert len(mail.outbox) == 1
        assert mail.outbox[0].to == [user.email]
        # Djoser renders the HTML template as an alternative part,
        # not the plain-text body.
        html = mail.outbox[0].alternatives[0][0]
        assert "/reset-password?uid=" in html

    def test_unknown_email_indistinguishable(self, api):
        res = api.post(
            "/api/v1/auth/users/reset_password/",
            {"email": "nobody@example.com"},
        )
        assert res.status_code == 204
        assert len(mail.outbox) == 0

    def test_confirm_resets_password(self, api, user):
        uid, token = self._uid_token(user)
        res = self._confirm(api, uid, token)
        assert res.status_code == 204
        user.refresh_from_db()
        assert user.check_password("newpass123")
        assert not user.check_password("pass12345")

    def test_token_single_use(self, api, user):
        """Token hashes the old password — after confirm it no longer
        matches, so the same link can't be replayed."""
        uid, token = self._uid_token(user)
        assert self._confirm(api, uid, token).status_code == 204
        res = self._confirm(api, uid, token, password="another456")
        assert res.status_code == 400
        user.refresh_from_db()
        assert user.check_password("newpass123")

    def test_bad_token_rejected(self, api, user):
        uid, _ = self._uid_token(user)
        res = self._confirm(api, uid, "bogus-token")
        assert res.status_code == 400
        user.refresh_from_db()
        assert user.check_password("pass12345")

    def test_bad_uid_rejected(self, api, user):
        _, token = self._uid_token(user)
        res = self._confirm(api, "bogus-uid", token)
        assert res.status_code == 400
        user.refresh_from_db()
        assert user.check_password("pass12345")

    def test_login_with_new_password(self, api, user):
        uid, token = self._uid_token(user)
        self._confirm(api, uid, token)
        res = api.post(
            "/api/v1/auth/jwt/create/",
            {"username": user.username, "password": "newpass123"},
        )
        assert res.status_code == 200
        assert "access" in res.data


class TestSocialAuthConfig:
    """Google OAuth plumbing — the real OAuth dance needs Google, but
    the wiring must be right or prod breaks silently."""

    def test_allowed_redirect_uri_covers_frontend_callback(self):
        from django.conf import settings as dj
        from djoser.conf import settings as djoser_settings

        expected = f"{dj.FRONTEND_URL}/auth/callback"
        # djoser.social validates against its own conf object…
        assert expected in djoser_settings.SOCIAL_AUTH_ALLOWED_REDIRECT_URIS
        # …and social_core sanitizes against the top-level setting.
        assert expected in dj.SOCIAL_AUTH_ALLOWED_REDIRECT_URIS

    def test_google_backend_configured(self):
        from django.conf import settings as dj

        assert "social_core.backends.google.GoogleOAuth2" in (
            dj.AUTHENTICATION_BACKENDS
        )

    def test_oauth_endpoints_unmounted_without_credentials(self, api):
        """With no GOOGLE_OAUTH_CLIENT_ID the /auth/o/ routes aren't
        mounted — a clean 404, not a 500."""
        if not __import__(
            "django.conf", fromlist=["settings"]
        ).settings.SOCIAL_AUTH_GOOGLE_OAUTH2_KEY:
            res = api.get(
                "/api/v1/auth/o/google-oauth2/?redirect_uri=http://x/auth/callback"
            )
            assert res.status_code == 404

    def test_cors_allows_credentials(self, api):
        """The OAuth state nonce travels in the session cookie — the
        browser drops it on credentialed fetches unless the API emits
        Access-Control-Allow-Credentials."""
        res = api.post(
            "/api/v1/auth/jwt/refresh/",
            {},
            format="json",
            HTTP_ORIGIN="http://localhost:3000",
        )
        assert res["Access-Control-Allow-Credentials"] == "true"
