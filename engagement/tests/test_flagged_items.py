"""Tests for the engagement app: likes ownership, notes, tags."""

import pytest

from engagement.models import Comment, FlaggedItem

pytestmark = pytest.mark.django_db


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
