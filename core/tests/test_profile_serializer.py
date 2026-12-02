"""Regression tests for the core app."""

import pytest

from core.serializers import StudentProfileSerializer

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
