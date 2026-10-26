"""Regression tests for the core app."""

import pytest
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

pytestmark = pytest.mark.django_db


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
