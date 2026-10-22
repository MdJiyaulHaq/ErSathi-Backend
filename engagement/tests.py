"""Tests for the engagement app: likes ownership, notes, tags."""

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError

from engagement.models import LikedItem, Tag, TaggedItem, UserNote
from taxonomy.models import Subject

pytestmark = pytest.mark.django_db


class TestLikes:
    """Likes are owned by User directly (the old model pointed at
    StudentProfile — the platform's one ownership anomaly)."""

    def test_user_owns_like_directly(self, user, subject):
        like = LikedItem.objects.create(
            user=user,
            content_type=ContentType.objects.get_for_model(Subject),
            object_id=subject.pk,
        )
        assert like.user == user

    def test_duplicate_like_rejected(self, user, subject):
        ct = ContentType.objects.get_for_model(Subject)
        LikedItem.objects.create(user=user, content_type=ct, object_id=subject.pk)
        with pytest.raises(Exception):
            LikedItem.objects.create(user=user, content_type=ct, object_id=subject.pk)

    def test_staff_and_owner_scoping(self, api, user, staff_user, subject):
        ct = ContentType.objects.get_for_model(Subject)
        LikedItem.objects.create(user=user, content_type=ct, object_id=subject.pk)

        api.force_authenticate(user)
        response = api.get("/api/v1/likes/")
        assert response.status_code == 200
        assert response.data["count"] == 1

        api.force_authenticate(staff_user)
        response = api.get("/api/v1/likes/")
        assert response.status_code == 200
        assert response.data["count"] == 1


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
    def test_tag_and_tagged_item(self, subject):
        tag = Tag.objects.create(label="High Yield")
        item = TaggedItem.objects.create(
            tag=tag,
            content_type=ContentType.objects.get_for_model(Subject),
            object_id=subject.pk,
        )
        assert tag.slug == "high-yield"
        assert item.content_object == subject

    def test_duplicate_tagging_rejected(self, subject):
        tag = Tag.objects.create(label="Revision")
        ct = ContentType.objects.get_for_model(Subject)
        TaggedItem.objects.create(tag=tag, content_type=ct, object_id=subject.pk)
        with pytest.raises(Exception):
            TaggedItem.objects.create(tag=tag, content_type=ct, object_id=subject.pk)
