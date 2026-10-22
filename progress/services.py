"""Progress domain services — the single sanctioned entry point for
recording practice answers. Every practice answer flows through
record_practice_answer, which atomically:

1. validates the option belongs to the question
2. appends a QuestionAttempt (history)
3. schedules the question's ReviewCard (SM-2) and logs the review
4. updates SkillMastery for topic-tagged questions
"""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import QuestionAttempt, ReviewCard, ReviewLog, SkillMastery

MASTERY_POINTS_PER_CORRECT = 20


def _compute_level(points):
    if points <= 0:
        return SkillMastery.Level.NOT_STARTED
    if points >= 100:
        return SkillMastery.Level.MASTERED
    if points >= 80:
        return SkillMastery.Level.PROFICIENT
    if points >= 50:
        return SkillMastery.Level.FAMILIAR
    return SkillMastery.Level.ATTEMPTED


@transaction.atomic
def record_practice_answer(
    *,
    user,
    question,
    selected_answer,
    time_taken=None,
    source=QuestionAttempt.Source.PRACTICE,
):
    if selected_answer is not None and selected_answer.question_id != question.pk:
        raise ValidationError(
            {"selected_answer": "Option does not belong to this question."}
        )

    is_correct = bool(selected_answer and selected_answer.is_correct)
    attempt = QuestionAttempt.objects.create(
        user=user,
        question=question,
        selected_answer=selected_answer,
        is_correct=is_correct,
        time_taken=time_taken,
        source=source,
    )

    if selected_answer is not None:
        card, _ = ReviewCard.objects.get_or_create(user=user, question=question)
        rating = 4 if is_correct else 1  # SM-2: good / again
        card.apply_review(rating=rating)
        ReviewLog.objects.create(
            card=card,
            rating=rating,
            is_correct=is_correct,
            selected_option=selected_answer,
            time_taken=time_taken,
            source=source,
        )

    if question.topic_id is not None:
        update_mastery(
            user=user, topic_id=question.topic_id, is_correct=is_correct
        )

    return attempt


def update_mastery(*, user, topic_id, is_correct):
    mastery, _ = SkillMastery.objects.get_or_create(user=user, topic_id=topic_id)
    mastery.questions_attempted += 1
    if is_correct:
        mastery.questions_correct += 1
        mastery.mastery_points = min(
            100, mastery.mastery_points + MASTERY_POINTS_PER_CORRECT
        )
    mastery.last_reviewed_at = timezone.now()
    mastery.level = _compute_level(mastery.mastery_points)
    mastery.save()
    return mastery


def due_review_cards(user, limit=20):
    """Cards due for spaced-repetition review, oldest due first."""
    return (
        ReviewCard.objects.filter(user=user, due_at__lte=timezone.now())
        .select_related("question", "question__chapter", "question__topic")
        .prefetch_related("question__options")[:limit]
    )
