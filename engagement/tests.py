"""Tests for the engagement app: likes ownership, notes, tags."""

import pytest
from django.core.exceptions import ValidationError

from engagement.models import (
    BookmarkedItem,
    Comment,
    FlaggedItem,
    LikedItem,
    Tag,
    TaggedItem,
    UserNote,
)
from questions.models import Question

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


class TestUserNote:
    def test_note_on_question(self, user, question):
        note = UserNote.objects.create(user=user, question=question, body="remember")
        assert note.topic is None

    def test_note_needs_exactly_one_target(self, user, question, topic):
        with pytest.raises(ValidationError):
            UserNote(user=user, body="x").clean()

        note = UserNote(user=user, question=question, topic=topic, body="x")
        with pytest.raises(ValidationError):
            note.clean()

    def test_owner_scoping(self, api, user, staff_user, question):
        UserNote.objects.create(user=user, question=question, body="mine")
        other = staff_user
        UserNote.objects.create(user=other, question=question, body="theirs")

        api.force_authenticate(user)
        response = api.get("/api/v1/notes/")
        assert response.status_code == 200
        bodies = {row["body"] for row in response.data["results"]}
        assert bodies == {"mine"}


class TestTags:
    def test_tag_and_tagged_item(self, question):
        tag = Tag.objects.create(label="High Yield")
        item = TaggedItem.objects.create(tag=tag, question=question)
        assert tag.slug == "high-yield"
        assert item.question == question

    def test_duplicate_tagging_rejected(self, question):
        tag = Tag.objects.create(label="Revision")
        TaggedItem.objects.create(tag=tag, question=question)
        with pytest.raises(Exception):
            TaggedItem.objects.create(tag=tag, question=question)


class TestFlaggedItem:
    """Content reports: one flag per user per object (question or comment)."""

    def test_flag_question(self, user, question):
        flag = FlaggedItem.objects.create(
            user=user,
            question=question,
            reason=FlaggedItem.Reason.WRONG_ANSWER,
            detail="option B is wrong",
        )
        assert flag.status == FlaggedItem.Status.OPEN
        assert flag.question == question

    def test_flag_comment(self, user, question):
        comment = Comment.objects.create(user=user, question=question, body="x")
        flag = FlaggedItem.objects.create(
            user=user, comment=comment, reason="inappropriate"
        )
        assert flag.comment == comment

    def test_flag_requires_exactly_one_target(self, user, question):
        with pytest.raises(Exception):
            FlaggedItem.objects.create(user=user, reason="typo")

    def test_duplicate_flag_rejected(self, user, question):
        FlaggedItem.objects.create(user=user, question=question, reason="typo")
        with pytest.raises(Exception):
            FlaggedItem.objects.create(user=user, question=question, reason="other")

    def test_owner_scoping(self, api, user, staff_user, question):
        FlaggedItem.objects.create(user=user, question=question, reason="typo")
        FlaggedItem.objects.create(user=staff_user, question=question, reason="other")

        api.force_authenticate(user)
        response = api.get("/api/v1/flags/")
        assert response.status_code == 200
        assert response.data["count"] == 1

        api.force_authenticate(staff_user)
        response = api.get("/api/v1/flags/")
        assert response.data["count"] == 2

    def test_status_is_not_writable_by_flagger(self, api, user, question):
        api.force_authenticate(user)
        response = api.post(
            "/api/v1/flags/",
            {
                "question": question.pk,
                "reason": "wrong_answer",
                "status": "resolved",  # ignored — reporter can't self-resolve
            },
            format="json",
        )
        assert response.status_code == 201
        flag = FlaggedItem.objects.get(user=user)
        assert flag.status == FlaggedItem.Status.OPEN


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
