"""Regression tests for the core app."""

from unittest.mock import Mock

import pytest

from core.permissions import IsOwnerReadOnlyOrStaff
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
