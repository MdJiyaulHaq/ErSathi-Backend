"""Regression tests for the core app."""

import pytest

pytestmark = pytest.mark.django_db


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
