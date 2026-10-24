"""Tests for the typed question bank and single-gate review workflow."""

from unittest.mock import Mock

import pytest
from django.core.exceptions import ValidationError
from django.urls import resolve
from rest_framework import serializers as drf_serializers

from questions.models import AnswerOption, Question, QuestionReview
from questions.serializers import QuestionCreateSerializer
from questions.views import AnswerOptionViewSet, QuestionStemViewSet

pytestmark = pytest.mark.django_db


class TestQuestionCreateSerializer:
    """Regression: perform_create used to pass created_by while create() set it
    too -> TypeError: multiple values for 'created_by'. Serializer owns it."""

    def _payload(self, chapter, **overrides):
        payload = {
            "chapter": chapter,
            "text": "Derivative of x^2?",
            "marks": 1,
            "answer_options": [
                {"text": "x", "is_correct": False},
                {"text": "2x", "is_correct": True},
                {"text": "2", "is_correct": False},
                {"text": "x^2", "is_correct": False},
            ],
        }
        payload.update(overrides)
        return payload

    def test_create_sets_created_by_from_request_context(self, user, chapter):
        request = Mock(user=user)
        serializer = QuestionCreateSerializer(context={"request": request})
        question = serializer.create(self._payload(chapter))

        assert question.created_by == user
        assert question.status == Question.Status.DRAFT
        assert question.options.count() == 4
        assert question.options.filter(is_correct=True).count() == 1
        # positions are assigned from list order
        assert list(question.options.values_list("position", flat=True)) == [
            1,
            2,
            3,
            4,
        ]

    def test_rejects_too_few_options(self, chapter):
        serializer = QuestionCreateSerializer()
        payload = self._payload(chapter)
        payload["answer_options"] = payload["answer_options"][:1]
        with pytest.raises(drf_serializers.ValidationError):
            serializer.validate(payload)

    def test_rejects_too_many_options(self, chapter):
        serializer = QuestionCreateSerializer()
        payload = self._payload(chapter)
        payload["answer_options"] = payload["answer_options"] * 3  # 12 options
        with pytest.raises(drf_serializers.ValidationError):
            serializer.validate(payload)

    def test_requires_exactly_one_correct(self, chapter):
        serializer = QuestionCreateSerializer()
        payload = self._payload(chapter)
        payload["answer_options"][1]["is_correct"] = False
        with pytest.raises(drf_serializers.ValidationError):
            serializer.validate(payload)

    def test_true_false_needs_exactly_two_options(self, chapter):
        serializer = QuestionCreateSerializer()
        payload = self._payload(
            chapter,
            question_type=Question.QuestionType.TRUE_FALSE,
            answer_options=[
                {"text": "True", "is_correct": True},
                {"text": "False", "is_correct": False},
                {"text": "Neither", "is_correct": False},
            ],
        )
        with pytest.raises(drf_serializers.ValidationError):
            serializer.validate(payload)

    def test_unsupported_type_rejected(self, chapter):
        serializer = QuestionCreateSerializer()
        payload = self._payload(chapter, question_type=Question.QuestionType.MATCH)
        with pytest.raises(drf_serializers.ValidationError):
            serializer.validate(payload)


class TestReviewWorkflow:
    """Single-gate verification: a Content Manager decision publishes
    or returns to draft."""

    def test_full_path_publishes(self, draft_question, reviewer1):
        draft_question.submit_for_review()
        assert draft_question.status == Question.Status.IN_REVIEW

        draft_question.record_review(
            reviewer=reviewer1,
            decision=QuestionReview.Decision.APPROVED,
        )
        assert draft_question.status == Question.Status.PUBLISHED
        assert draft_question.reviews.count() == 1

    def test_only_drafts_can_submit(self, draft_question, reviewer1):
        draft_question.submit_for_review()
        with pytest.raises(ValidationError):
            draft_question.submit_for_review()  # already in review

    def test_only_in_review_can_be_decided(self, draft_question, reviewer1):
        with pytest.raises(ValidationError):
            # still a draft — nothing to review
            draft_question.record_review(
                reviewer=reviewer1,
                decision=QuestionReview.Decision.APPROVED,
            )

    def test_author_cannot_review_own_question(self, draft_question, author):
        draft_question.submit_for_review()
        with pytest.raises(ValidationError):
            draft_question.record_review(
                reviewer=author,
                decision=QuestionReview.Decision.APPROVED,
            )

    def test_cannot_review_after_decision(self, draft_question, reviewer1):
        draft_question.submit_for_review()
        draft_question.record_review(
            reviewer=reviewer1,
            decision=QuestionReview.Decision.APPROVED,
        )
        with pytest.raises(ValidationError):
            # published — no further decisions
            draft_question.record_review(
                reviewer=reviewer1,
                decision=QuestionReview.Decision.APPROVED,
            )

    def test_rejection_requires_comment(self, draft_question, reviewer1):
        draft_question.submit_for_review()
        with pytest.raises(ValidationError):
            draft_question.record_review(
                reviewer=reviewer1,
                decision=QuestionReview.Decision.REJECTED,
                comment="",
            )

    def test_rejection_returns_question_to_draft(self, draft_question, reviewer1):
        draft_question.submit_for_review()
        draft_question.record_review(
            reviewer=reviewer1,
            decision=QuestionReview.Decision.REJECTED,
            comment="Answer key is wrong.",
        )
        assert draft_question.status == Question.Status.DRAFT
        review = draft_question.reviews.get()
        assert review.comment == "Answer key is wrong."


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


class TestAnswerOptionViewSet:
    """Regression: the viewset referenced model fields that don't exist
    (created_by, created_at, updated_at) -> 500 on filter/order."""

    def test_filterset_and_ordering_fields_exist_on_model(self):
        model_fields = {f.name for f in AnswerOption._meta.get_fields()}
        for field in AnswerOptionViewSet.filterset_fields:
            assert field in model_fields
        for field in AnswerOptionViewSet.ordering_fields:
            assert field in model_fields

    def test_viewsets_are_routed(self):
        assert resolve("/api/v1/questions/options/").func.cls is AnswerOptionViewSet
        assert resolve("/api/v1/questions/stems/").func.cls is QuestionStemViewSet


class TestReviewCap:
    """Content Managers: 30 review decisions/day — enforced in
    record_review so both the API and admin paths share the cap."""

    def _seed_reviews(self, reviewer, question, n):
        for _ in range(n):
            QuestionReview.objects.create(
                question=question,
                reviewer=reviewer,
                step=1,
                decision=QuestionReview.Decision.APPROVED,
                comment="seed",
            )

    def test_review_cap_blocks_31st_decision(self, draft_question, staff_user):
        self._seed_reviews(staff_user, draft_question, 30)
        draft_question.submit_for_review()
        with pytest.raises(ValidationError):
            draft_question.record_review(
                reviewer=staff_user,
                decision=QuestionReview.Decision.APPROVED,
            )

    def test_review_cap_29_reviews_still_allows(self, draft_question, staff_user):
        self._seed_reviews(staff_user, draft_question, 29)
        draft_question.submit_for_review()
        draft_question.record_review(
            reviewer=staff_user,
            decision=QuestionReview.Decision.APPROVED,
        )
        draft_question.refresh_from_db()
        assert draft_question.status == Question.Status.PUBLISHED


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


class TestQuestionAdminGates:
    """A contributor who submits a question must never see the review
    controls — approve/reject belong to Content Managers. The author
    sees pipeline status ('Pending approval' / 'Approved') instead."""

    def _make_contributor(self, author):
        """Group + is_staff (the instant grant), plus real group perms
        so the changelist resolves like production."""
        from django.contrib.auth.models import Group
        from django.core.management import call_command

        from core.permissions import CONTRIBUTOR_GROUP

        call_command("setup_groups")
        author.groups.add(Group.objects.get(name=CONTRIBUTOR_GROUP))
        author.is_staff = True
        author.save(update_fields=["is_staff"])

    def test_contributor_sees_status_not_review_controls(
        self, client, author, draft_question
    ):
        draft_question.submit_for_review()
        self._make_contributor(author)
        client.force_login(author)

        r = client.get("/admin/questions/question/")

        assert r.status_code == 200
        html = r.content.decode()
        assert "Pending approval" in html
        # No review controls — not as row chips, not as bulk actions.
        assert f"{draft_question.pk}/approve/" not in html
        assert f"{draft_question.pk}/reject/" not in html
        assert "approve_gate" not in html
        assert "reject_gate" not in html

    def test_published_row_shows_approved_to_author(
        self, client, author, published_question
    ):
        self._make_contributor(author)
        client.force_login(author)

        r = client.get("/admin/questions/question/")

        assert "Approved" in r.content.decode()

    def test_reviewer_sees_review_controls(self, client, staff_user, draft_question):
        from django.core.management import call_command

        call_command("setup_groups")  # real CM perms for the changelist
        draft_question.submit_for_review()
        client.force_login(staff_user)

        r = client.get("/admin/questions/question/")

        html = r.content.decode()
        assert f"{draft_question.pk}/approve/" in html
        assert f"{draft_question.pk}/reject/" in html
        assert "approve_gate" in html
