"""Tests for the engagement app: likes ownership, notes, tags."""

import pytest

from engagement.models import BookmarkedItem

pytestmark = pytest.mark.django_db


class TestBookmarkedItem:
    """Personal save-for-later queue, generic like likes."""

    def test_bookmark_question(self, user, question):
        mark = BookmarkedItem.objects.create(user=user, question=question)
        assert mark.question == question

    def test_duplicate_bookmark_rejected(self, user, question):
        BookmarkedItem.objects.create(user=user, question=question)
        with pytest.raises(Exception):
            BookmarkedItem.objects.create(user=user, question=question)

    def test_owner_scoping(self, api, user, staff_user, question):
        BookmarkedItem.objects.create(user=user, question=question)
        BookmarkedItem.objects.create(user=staff_user, question=question)

        api.force_authenticate(user)
        response = api.get("/api/v1/bookmarks/")
        assert response.data["count"] == 1

        api.force_authenticate(staff_user)
        response = api.get("/api/v1/bookmarks/")
        # Personal queue — staff see only their own bookmark.
        assert response.data["count"] == 1
