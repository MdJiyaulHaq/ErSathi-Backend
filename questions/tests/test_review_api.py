"""API-level tests for the review queue endpoint.

The model workflow (record_review) is covered in
test_review_workflow.py; these tests pin the HTTP surface the
/contribute page drives: permission gates, status transitions via
POST /questions/{id}/reviews/, answer-key visibility, and the
?status=in_review queue filter.
"""

import pytest
from django.contrib.auth.models import Group
from django.core.management import call_command

from core.permissions import CONTRIBUTOR_GROUP
from questions.models import Question

pytestmark = pytest.mark.django_db


def _make_contributor(user):
    """Grant the Contributor group + is_staff (admin login) like
    test_admin_gates does — the instant grant path."""
    call_command("setup_groups")
    user.groups.add(Group.objects.get(name=CONTRIBUTOR_GROUP))
    user.is_staff = True
    user.save(update_fields=["is_staff"])


class TestReviewApi:
    """POST /questions/{id}/reviews/ — the CM decision endpoint."""

    def test_superuser_can_review_without_content_manager_group(
        self, api, user, draft_question
    ):
        user.is_superuser = True
        user.is_staff = True
        user.save(update_fields=["is_superuser", "is_staff"])
        draft_question.submit_for_review()
        api.force_authenticate(user)

        response = api.post(
            f"/api/v1/questions/{draft_question.id}/reviews/",
            {"decision": "approved"},
            format="json",
        )

        assert response.status_code == 201
        draft_question.refresh_from_db()
        assert draft_question.status == Question.Status.PUBLISHED

    def test_cm_approve_publishes(self, api, staff_user, draft_question):
        draft_question.submit_for_review()
        api.force_authenticate(staff_user)
        res = api.post(
            f"/api/v1/questions/{draft_question.id}/reviews/",
            {"decision": "approved"},
            format="json",
        )
        assert res.status_code == 201
        draft_question.refresh_from_db()
        assert draft_question.status == Question.Status.PUBLISHED
        assert draft_question.reviews.count() == 1

    def test_cm_reject_without_comment_returns_400(
        self, api, staff_user, draft_question
    ):
        draft_question.submit_for_review()
        api.force_authenticate(staff_user)
        res = api.post(
            f"/api/v1/questions/{draft_question.id}/reviews/",
            {"decision": "rejected"},
            format="json",
        )
        assert res.status_code == 400
        draft_question.refresh_from_db()
        assert draft_question.status == Question.Status.IN_REVIEW

    def test_cm_reject_with_comment_returns_to_draft(
        self, api, staff_user, draft_question
    ):
        draft_question.submit_for_review()
        api.force_authenticate(staff_user)
        res = api.post(
            f"/api/v1/questions/{draft_question.id}/reviews/",
            {"decision": "rejected", "comment": "Key is wrong."},
            format="json",
        )
        assert res.status_code == 201
        draft_question.refresh_from_db()
        assert draft_question.status == Question.Status.DRAFT
        assert draft_question.reviews.get().comment == "Key is wrong."

    def test_contributor_cannot_review(self, api, author, draft_question):
        """Contributors author drafts — review rights belong to CMs.
        The object permission rejects any action but `submit`."""
        draft_question.submit_for_review()
        _make_contributor(author)
        api.force_authenticate(author)
        res = api.post(
            f"/api/v1/questions/{draft_question.id}/reviews/",
            {"decision": "approved"},
            format="json",
        )
        assert res.status_code == 403
        draft_question.refresh_from_db()
        assert draft_question.status == Question.Status.IN_REVIEW

    def test_student_cannot_review(self, api, user, draft_question):
        draft_question.submit_for_review()
        api.force_authenticate(user)
        res = api.post(
            f"/api/v1/questions/{draft_question.id}/reviews/",
            {"decision": "approved"},
            format="json",
        )
        assert res.status_code == 403

    def test_get_reviews_returns_audit_log(self, api, staff_user, published_question):
        api.force_authenticate(staff_user)
        res = api.get(f"/api/v1/questions/{published_question.id}/reviews/")
        assert res.status_code == 200
        assert len(res.data) == 1
        assert res.data[0]["decision"] == "approved"
        assert res.data[0]["reviewer_username"] == "reviewer1"


class TestAnswerKeyVisibility:
    """is_correct is stripped for non-privileged readers — answers
    stay server-side until a CM approves."""

    def test_student_never_sees_is_correct(self, api, user, published_question):
        api.force_authenticate(user)
        res = api.get(f"/api/v1/questions/{published_question.id}/")
        assert res.status_code == 200
        for option in res.data["options"]:
            assert "is_correct" not in option

    def test_staff_sees_is_correct(self, api, staff_user, published_question):
        api.force_authenticate(staff_user)
        res = api.get(f"/api/v1/questions/{published_question.id}/")
        assert res.status_code == 200
        assert any(o["is_correct"] for o in res.data["options"])


class TestReviewQueueFilter:
    """?status=in_review is the CM queue — scoped so non-privileged
    users only ever see their OWN in-review questions."""

    def test_staff_sees_all_in_review(
        self, api, staff_user, draft_question, chapter, author
    ):
        other = Question.objects.create(
            chapter=chapter, text="Other?", marks=1, created_by=author
        )
        draft_question.submit_for_review()
        other.submit_for_review()
        api.force_authenticate(staff_user)
        res = api.get("/api/v1/questions/?status=in_review")
        assert res.status_code == 200
        ids = {row["id"] for row in res.data["results"]}
        assert draft_question.id in ids
        assert other.id in ids

    def test_student_sees_only_own_in_review(
        self, api, user, draft_question, chapter, author
    ):
        # draft_question belongs to `author`; give `user` their own
        # in-review question and confirm the author's stays hidden.
        mine = Question.objects.create(
            chapter=chapter, text="Mine?", marks=1, created_by=user
        )
        draft_question.submit_for_review()
        mine.submit_for_review()
        api.force_authenticate(user)
        res = api.get("/api/v1/questions/?status=in_review")
        assert res.status_code == 200
        ids = {row["id"] for row in res.data["results"]}
        assert mine.id in ids
        assert draft_question.id not in ids

    def test_student_never_sees_others_drafts_via_status_filter(
        self, api, user, draft_question
    ):
        """?status=draft must not leak other authors' drafts either."""
        api.force_authenticate(user)
        res = api.get("/api/v1/questions/?status=draft")
        assert res.status_code == 200
        ids = {row["id"] for row in res.data["results"]}
        assert draft_question.id not in ids
