"""Regression tests for the likes app."""

import pytest
from django.contrib.contenttypes.models import ContentType

from core.permissions import IsOwnerOrStaff, _owner_matches
from likes.models import LikedItem
from subjects.models import Subject

pytestmark = pytest.mark.django_db


class TestOwnerMatching:
    """Regression: LikedItem.student is a StudentProfile but IsOwnerOrStaff
    compared it against request.user (a User) — always False, owners got 403."""

    def test_profile_owner_matches(self, user, student_profile, subject):
        like = LikedItem.objects.create(
            student=student_profile,
            content_type=ContentType.objects.get_for_model(Subject),
            object_id=subject.pk,
        )
        assert _owner_matches(like, user) is True

    def test_other_user_does_not_match(
        self, user, student_profile, subject, staff_user
    ):
        like = LikedItem.objects.create(
            student=student_profile,
            content_type=ContentType.objects.get_for_model(Subject),
            object_id=subject.pk,
        )
        # staff_user is staff — _owner_matches is only reached for non-staff,
        # but the compare itself must still be False for the wrong user.
        assert _owner_matches(like, staff_user) is False

    def test_user_fk_owner_matches(self, user):
        """Progress/attempt objects point student directly at User."""

        class FakeAttempt:
            student = user

        assert _owner_matches(FakeAttempt(), user) is True
