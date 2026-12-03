"""Tests for the typed question bank and single-gate review workflow."""

import pytest
from django.core.exceptions import ValidationError

from questions.models import Question, QuestionReview

pytestmark = pytest.mark.django_db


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

    @pytest.mark.django_db(transaction=True)
    def test_stale_question_instance_cannot_record_second_decision(
        self, draft_question, reviewer1, reviewer2
    ):
        draft_question.submit_for_review()
        stale_question = Question.objects.get(pk=draft_question.pk)

        draft_question.record_review(
            reviewer=reviewer1,
            decision=QuestionReview.Decision.APPROVED,
        )

        with pytest.raises(ValidationError):
            stale_question.record_review(
                reviewer=reviewer2,
                decision=QuestionReview.Decision.REJECTED,
                comment="This must not override approval.",
            )

        assert QuestionReview.objects.filter(question=draft_question).count() == 1
        assert (
            Question.objects.get(pk=draft_question.pk).status
            == Question.Status.PUBLISHED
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
