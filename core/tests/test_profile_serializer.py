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

    @pytest.mark.parametrize(
        ("phone", "expected"),
        [
            ("9841000001", "+9779841000001"),
            ("00977 984-100-0001", "+9779841000001"),
            ("+977 (984) 100-0001", "+9779841000001"),
        ],
    )
    def test_phone_formats_are_normalized(self, student_profile, phone, expected):
        serializer = StudentProfileSerializer(
            student_profile, data={"phone": phone}, partial=True
        )

        assert serializer.is_valid(), serializer.errors
        assert serializer.validated_data["phone"] == expected

    @pytest.mark.parametrize("phone", ["not-a-number", "123", "+", "+012345678"])
    def test_invalid_phone_is_a_phone_field_error(self, student_profile, phone):
        serializer = StudentProfileSerializer(
            student_profile, data={"phone": phone}, partial=True
        )

        assert not serializer.is_valid()
        assert "phone" in serializer.errors

    def test_invalid_phone_patch_returns_granular_api_error(self, api, student_profile):
        api.force_authenticate(user=student_profile.user)

        response = api.patch(
            "/api/v1/student-profiles/me/",
            {"phone": "not-a-number"},
            format="json",
        )

        assert response.status_code == 400
        assert "phone" in response.data
        assert "international format" in response.data["phone"][0]
