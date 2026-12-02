"""Tests for the typed question bank and single-gate review workflow."""

import pytest

pytestmark = pytest.mark.django_db


class TestQuestionVisibility:
    """Students see published questions only; authors see their own drafts."""

    def test_student_sees_only_published(self, api, user, published_question, question):
        api.force_authenticate(user)
        response = api.get("/api/v1/questions/")
        assert response.status_code == 200
        ids = {row["id"] for row in response.data["results"]}
        assert published_question.id in ids
        assert question.id not in ids  # someone else's draft

    def test_author_sees_own_draft(self, api, author, draft_question, question):
        api.force_authenticate(author)
        response = api.get("/api/v1/questions/")
        assert response.status_code == 200
        ids = {row["id"] for row in response.data["results"]}
        assert draft_question.id in ids  # own draft
        assert question.id not in ids  # unowned draft stays hidden

    def test_staff_sees_all_statuses(
        self, api, staff_user, published_question, question
    ):
        api.force_authenticate(staff_user)
        response = api.get("/api/v1/questions/")
        assert response.status_code == 200
        ids = {row["id"] for row in response.data["results"]}
        assert published_question.id in ids
        assert question.id in ids  # drafts visible to staff
