"""Regression tests for the core app."""

import pytest
from rest_framework_simplejwt.tokens import RefreshToken

pytestmark = pytest.mark.django_db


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
