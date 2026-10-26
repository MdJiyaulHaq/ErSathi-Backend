"""Tests for the engagement app: likes ownership, notes, tags."""

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from engagement.models import UserNote

pytestmark = pytest.mark.django_db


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

    def test_db_rejects_note_with_no_target(self, user):
        """The CHECK constraint — raw ORM writes skip clean()."""
        with pytest.raises(IntegrityError):
            with transaction.atomic():
                UserNote.objects.create(user=user, body="no target")

    def test_db_rejects_note_with_both_targets(self, user, question, topic):
        with pytest.raises(IntegrityError):
            with transaction.atomic():
                UserNote.objects.create(
                    user=user, question=question, topic=topic, body="both"
                )
