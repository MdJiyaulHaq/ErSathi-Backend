"""Regression tests for the core app."""

import pytest
from django.core.exceptions import ValidationError

from core.models import RoleApplication

pytestmark = pytest.mark.django_db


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
