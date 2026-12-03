"""Regression tests for the core app."""

from unittest.mock import Mock

import pytest

from core.permissions import (
    ADMIN_GROUP,
    IsOwnerReadOnlyOrStaff,
    is_admin,
    is_privileged,
)

pytestmark = pytest.mark.django_db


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


class TestRoleTierPermissions:
    def test_content_manager_can_review_but_not_manage_roles(self, staff_user):
        assert is_privileged(staff_user)
        assert not is_admin(staff_user)

    def test_administrator_group_can_review_and_manage_roles(self, user):
        from django.contrib.auth.models import Group

        user.groups.add(Group.objects.get_or_create(name=ADMIN_GROUP)[0])

        assert is_privileged(user)
        assert is_admin(user)

    def test_superuser_can_review_and_manage_roles_without_groups(self, user):
        user.is_superuser = True
        user.is_staff = True
        user.save(update_fields=["is_superuser", "is_staff"])

        assert not user.groups.exists()
        assert is_privileged(user)
        assert is_admin(user)
