"""Tests for the engagement app: likes ownership, notes, tags."""

import pytest
from django.core.exceptions import ValidationError

from engagement.models import Comment
from questions.models import Question

pytestmark = pytest.mark.django_db


class TestComment:
    """Threaded discussion: one-level nesting, same-target replies."""

    def test_top_level_and_reply(self, user, question):
        parent = Comment.objects.create(user=user, question=question, body="parent")
        reply = Comment.objects.create(
            user=user, question=question, parent=parent, body="reply"
        )
        reply.full_clean()  # clean() rules must pass
        assert parent.replies.count() == 1

    def test_reply_nesting_limited_to_one_level(self, user, question):
        parent = Comment.objects.create(user=user, question=question, body="a")
        reply = Comment.objects.create(
            user=user, question=question, parent=parent, body="b"
        )
        nested = Comment(user=user, question=question, parent=reply, body="c")
        with pytest.raises(ValidationError):
            nested.full_clean()

    def test_cross_object_reply_rejected(self, user, question, chapter):
        parent = Comment.objects.create(user=user, question=question, body="on q1")
        other = Question.objects.create(chapter=chapter, text="other?")
        stray = Comment(user=user, question=other, parent=parent, body="wrong thread")
        with pytest.raises(ValidationError):
            stray.full_clean()

    def test_public_read_and_soft_delete(self, api, user, staff_user, question):
        comment = Comment.objects.create(user=user, question=question, body="visible")
        # Public discussion — anyone authenticated reads all comments.
        api.force_authenticate(staff_user)
        response = api.get("/api/v1/comments/")
        assert response.status_code == 200
        assert response.data["count"] == 1

        # Owner delete → soft-delete, row stays for thread context.
        api.force_authenticate(user)
        response = api.delete(f"/api/v1/comments/{comment.pk}/")
        assert response.status_code == 204
        comment.refresh_from_db()
        assert comment.is_deleted is True
