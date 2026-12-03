"""Regression tests for the core app."""

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from core.contribution_limits import contribution_cap, is_verified_contributor
from core.models import Notification, RoleApplication
from core.permissions import CONTRIBUTOR_GROUP, user_in_groups

pytestmark = pytest.mark.django_db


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

    def test_superuser_status_exposes_review_rights_without_cm_group(self, api, user):
        user.is_superuser = True
        user.is_staff = True
        user.save(update_fields=["is_superuser", "is_staff"])
        api.force_authenticate(user)

        response = api.get("/api/v1/role-applications/me/")

        assert response.status_code == 200
        assert response.data["can_review"] is True
        assert response.data["is_content_manager"] is False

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

    def test_db_blocks_duplicate_pending_rows(self, pending_app, user):
        """The partial unique constraint — a second pending row can't
        exist even via raw ORM writes that skip check_eligible()."""
        with pytest.raises(IntegrityError):
            with transaction.atomic():
                RoleApplication.objects.create(
                    user=user,
                    target_role=RoleApplication.TargetRole.CONTRIBUTOR,
                )

    def test_new_pending_allowed_after_decision(self, pending_app, user, staff_user):
        """The constraint is partial — decided rows don't block a new
        pending application for the same user and role."""
        pending_app.decide(staff_user, approve=False, note="Not yet.")
        app = RoleApplication.objects.create(
            user=user,
            target_role=RoleApplication.TargetRole.CONTRIBUTOR,
        )
        assert app.status == RoleApplication.Status.PENDING
