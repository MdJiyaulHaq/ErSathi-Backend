"""Tests for the engagement app: likes ownership, notes, tags."""

import pytest

from engagement.models import LikedItem

pytestmark = pytest.mark.django_db


class TestLikes:
    """Likes are owned by User directly (the old model pointed at
    StudentProfile — the platform's one ownership anomaly)."""

    def test_user_owns_like_directly(self, user, question):
        like = LikedItem.objects.create(user=user, question=question)
        assert like.user == user

    def test_duplicate_like_rejected(self, user, question):
        LikedItem.objects.create(user=user, question=question)
        with pytest.raises(Exception):
            LikedItem.objects.create(user=user, question=question)

    def test_staff_and_owner_scoping(self, api, user, staff_user, question):
        LikedItem.objects.create(user=user, question=question)

        api.force_authenticate(user)
        response = api.get("/api/v1/likes/")
        assert response.status_code == 200
        assert response.data["count"] == 1

        api.force_authenticate(staff_user)
        response = api.get("/api/v1/likes/")
        assert response.status_code == 200
        # Personal queue — staff see their own likes, not everyone's.
        assert response.data["count"] == 0
