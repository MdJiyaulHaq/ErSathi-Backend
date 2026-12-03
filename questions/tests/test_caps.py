"""Tests for the typed question bank and single-gate review workflow."""

import pytest

from questions.models import Question

pytestmark = pytest.mark.django_db


class TestContributionCapApi:
    """POST /questions/ enforces the daily cap — 400 with a readable
    message once an unverified contributor hits 10."""

    PAYLOAD = {
        "question_type": "single_best_answer",
        "text": "Cap probe?",
        "marks": 1,
        "difficulty": "easy",
        "answer_options": [
            {"text": "a", "is_correct": True},
            {"text": "b", "is_correct": False},
        ],
    }

    def test_11th_contribution_returns_400(self, api, user, chapter):
        from core.models import RoleApplication

        RoleApplication.apply(user, RoleApplication.TargetRole.CONTRIBUTOR)
        for i in range(10):
            Question.objects.create(
                created_by=user, chapter=chapter, text=f"q{i}", marks=1
            )
        api.force_authenticate(user=user)
        res = api.post(
            "/api/v1/questions/",
            {**self.PAYLOAD, "chapter": chapter.id},
            format="json",
        )
        assert res.status_code == 400
        assert "Daily contribution limit" in str(res.data)

    def test_under_cap_contribution_succeeds(self, api, user, chapter):
        from core.models import RoleApplication

        RoleApplication.apply(user, RoleApplication.TargetRole.CONTRIBUTOR)
        api.force_authenticate(user=user)
        res = api.post(
            "/api/v1/questions/",
            {**self.PAYLOAD, "chapter": chapter.id},
            format="json",
        )
        assert res.status_code == 201

    def test_admin_add_form_enforces_contribution_cap(self, client, user, chapter):
        from django.core.management import call_command

        from core.models import RoleApplication

        call_command("setup_groups")
        RoleApplication.apply(user, RoleApplication.TargetRole.CONTRIBUTOR)
        for i in range(10):
            Question.objects.create(
                created_by=user, chapter=chapter, text=f"q{i}", marks=1
            )

        client.force_login(user)
        response = client.post("/admin/questions/question/add/", {})

        assert response.status_code == 200
        assert b"Daily contribution limit reached (10)" in response.content
