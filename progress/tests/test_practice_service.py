"""Tests for the progress app: practice flow, mastery, spaced repetition."""

from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from progress.models import QuestionAttempt, ReviewCard
from progress.services import due_review_cards, record_practice_answer
from questions.models import AnswerOption, Question

pytestmark = pytest.mark.django_db


class TestPracticeService:
    """record_practice_answer is the single entry point: attempt +
    review card + log + mastery, atomically."""

    def test_is_correct_computed_server_side(self, user, question_with_options):
        question, options = question_with_options
        correct = options[1]

        attempt = record_practice_answer(
            user=user, question=question, selected_answer=correct
        )

        assert attempt.is_correct is True
        assert attempt.user == user
        assert attempt.source == QuestionAttempt.Source.PRACTICE

    def test_foreign_option_rejected(self, user, question_with_options, chapter):
        target_question, _ = question_with_options
        stranger_question = Question.objects.create(
            chapter=chapter, text="A different question entirely?"
        )
        stranger_option = AnswerOption.objects.create(
            question=stranger_question, text="stranger"
        )
        with pytest.raises(ValidationError):
            record_practice_answer(
                user=user, question=target_question, selected_answer=stranger_option
            )

    def test_reanswering_appends_not_overwrites(self, user, question_with_options):
        """The old unique(student, question) made every question a one-shot.
        Practice platforms live on repetition — history appends."""
        question, options = question_with_options
        record_practice_answer(
            user=user, question=question, selected_answer=options[0]  # wrong
        )
        attempt = record_practice_answer(
            user=user, question=question, selected_answer=options[1]  # correct
        )

        assert QuestionAttempt.objects.filter(user=user, question=question).count() == 2
        assert attempt.is_correct is True

    def test_answer_schedules_review_card(self, user, question_with_options):
        question, options = question_with_options
        record_practice_answer(user=user, question=question, selected_answer=options[1])

        card = ReviewCard.objects.get(user=user, question=question)
        assert card.reps == 1
        assert card.interval_days == 1  # first successful rep
        assert card.due_at > timezone.now()
        log = card.logs.get()
        assert log.rating == 4  # SM-2 "good"
        assert log.is_correct is True

    def test_wrong_answer_lapses_card(self, user, question_with_options):
        question, options = question_with_options
        card, _ = ReviewCard.objects.get_or_create(user=user, question=question)
        card.reps = 3
        card.save()

        record_practice_answer(
            user=user, question=question, selected_answer=options[0]  # wrong
        )

        card.refresh_from_db()
        assert card.lapses == 1
        assert card.reps == 0
        assert card.interval_days == 1

    def test_due_queue_only_returns_due(self, user, question_with_options):
        question, options = question_with_options
        record_practice_answer(user=user, question=question, selected_answer=options[1])
        # card due tomorrow — nothing due now
        assert list(due_review_cards(user)) == []

        ReviewCard.objects.filter(user=user).update(
            due_at=timezone.now() - timedelta(hours=1)
        )
        assert len(list(due_review_cards(user))) == 1
