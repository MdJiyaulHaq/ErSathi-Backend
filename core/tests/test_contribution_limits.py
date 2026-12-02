"""Regression tests for the core app."""

import pytest
from django.core.exceptions import ValidationError

from core.contribution_limits import (
    contribution_cap,
    contributions_today,
    enforce_contribution_cap,
    enforce_review_cap,
    review_cap,
)
from core.models import RoleApplication

pytestmark = pytest.mark.django_db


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
