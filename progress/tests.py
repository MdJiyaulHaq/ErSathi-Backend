"""Tests for the progress app: practice flow, mastery, spaced repetition."""

from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.urls import resolve
from django.utils import timezone

from progress.models import (
    ChapterProgress,
    QuestionAttempt,
    ReviewCard,
    SkillMastery,
    StudyGoal,
)
from progress.serializers import QuestionAttemptSerializer
from progress.services import due_review_cards, record_practice_answer
from progress.views import ChapterProgressViewSet
from questions.models import AnswerOption, Question

pytestmark = pytest.mark.django_db


class TestChapterProgressSave:
    """Regression: models.py imported timezone from datetime (no .now()),
    so save() crashed at 100% completion."""

    def test_completion_at_100_sets_completion_date(self, user, chapter):
        progress = ChapterProgress.objects.create(
            user=user, chapter=chapter, completion_percentage=100
        )
        assert progress.completion_date is not None

    def test_below_100_leaves_completion_date_null(self, user, chapter):
        progress = ChapterProgress.objects.create(
            user=user, chapter=chapter, completion_percentage=50
        )
        assert progress.completion_date is None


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

    def test_reanswering_appends_not_overwrites(
        self, user, question_with_options
    ):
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
        record_practice_answer(
            user=user, question=question, selected_answer=options[1]
        )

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
        record_practice_answer(
            user=user, question=question, selected_answer=options[1]
        )
        # card due tomorrow — nothing due now
        assert list(due_review_cards(user)) == []

        ReviewCard.objects.filter(user=user).update(
            due_at=timezone.now() - timedelta(hours=1)
        )
        assert len(list(due_review_cards(user))) == 1


class TestSkillMastery:
    """Khan-style derived levels: 20 points per correct, thresholds
    attempted(1) / familiar(50) / proficient(80) / mastered(100)."""

    def test_mastery_updates_on_topic_questions(
        self, user, question_with_options, topic
    ):
        question, options = question_with_options
        question.topic = topic
        question.save()

        record_practice_answer(
            user=user, question=question, selected_answer=options[1]
        )

        mastery = SkillMastery.objects.get(user=user, topic=topic)
        assert mastery.questions_attempted == 1
        assert mastery.questions_correct == 1
        assert mastery.mastery_points == 20
        assert mastery.level == SkillMastery.Level.ATTEMPTED
        assert mastery.last_reviewed_at is not None

    def test_levels_progress_with_points(self, user, topic):
        mastery, _ = SkillMastery.objects.get_or_create(user=user, topic=topic)
        from progress.services import _compute_level

        assert _compute_level(0) == SkillMastery.Level.NOT_STARTED
        assert _compute_level(20) == SkillMastery.Level.ATTEMPTED
        assert _compute_level(50) == SkillMastery.Level.FAMILIAR
        assert _compute_level(80) == SkillMastery.Level.PROFICIENT
        assert _compute_level(100) == SkillMastery.Level.MASTERED

    def test_points_cap_at_100(self, user, question_with_options, topic):
        question, options = question_with_options
        question.topic = topic
        question.save()
        for _ in range(6):  # 6 correct answers would exceed 100 raw
            record_practice_answer(
                user=user, question=question, selected_answer=options[1]
            )

        mastery = SkillMastery.objects.get(user=user, topic=topic)
        assert mastery.mastery_points == 100
        assert mastery.level == SkillMastery.Level.MASTERED

    def test_untagged_questions_skip_mastery(self, user, question_with_options):
        question, options = question_with_options
        record_practice_answer(
            user=user, question=question, selected_answer=options[1]
        )
        assert SkillMastery.objects.filter(user=user).count() == 0


class TestQuestionAttemptSerializer:
    """Trust boundary: is_correct is computed server-side — a client must not
    be able to declare their own answer correct."""

    def test_is_correct_computed_from_selected_option(
        self, user, question_with_options
    ):
        question, options = question_with_options
        correct = options[1]

        serializer = QuestionAttemptSerializer(
            data={
                "question": question.pk,
                "selected_answer": correct.pk,
                "is_correct": False,  # client lies — server must override
            }
        )
        serializer.is_valid(raise_exception=True)
        attempt = serializer.save(user=user)

        assert attempt.is_correct is True

    def test_wrong_option_marks_attempt_incorrect(self, user, question_with_options):
        question, options = question_with_options
        wrong = options[0]

        serializer = QuestionAttemptSerializer(
            data={
                "question": question.pk,
                "selected_answer": wrong.pk,
                "is_correct": True,  # client lies the other way
            }
        )
        serializer.is_valid(raise_exception=True)
        attempt = serializer.save(user=user)

        assert attempt.is_correct is False


class TestChapterProgressRouting:
    """Regression: /progress/chapter-progress/ was routed to
    QuestionAttemptViewSet — ChapterProgressViewSet was unreachable."""

    def test_chapter_progress_route_uses_correct_viewset(self):
        match = resolve("/api/v1/progress/chapter-progress/")
        assert match.func.cls is ChapterProgressViewSet


class TestStudyGoal:
    """Daily targets — one row per user, progress derived from attempts."""

    def test_default_goal_is_20(self, user):
        goal = StudyGoal.objects.create(user=user)
        assert goal.daily_question_target == 20
        assert goal.is_active is True

    def test_create_upserts_instead_of_duplicating(self, api, user):
        api.force_authenticate(user)
        r1 = api.post("/api/v1/progress/study-goals/", {"daily_question_target": 30})
        assert r1.status_code == 201
        r2 = api.post("/api/v1/progress/study-goals/", {"daily_question_target": 50})
        assert r2.status_code == 200  # updated, not created
        assert StudyGoal.objects.filter(user=user).count() == 1
        assert StudyGoal.objects.get(user=user).daily_question_target == 50

    def test_today_counts_todays_attempts(self, api, user, question_with_options):
        question, options = question_with_options
        StudyGoal.objects.create(user=user, daily_question_target=3)

        record_practice_answer(user=user, question=question, selected_answer=options[1])
        record_practice_answer(user=user, question=question, selected_answer=options[0])

        api.force_authenticate(user)
        response = api.get("/api/v1/progress/study-goals/today/")
        assert response.status_code == 200
        data = response.data
        assert data["target"] == 3
        assert data["answered"] == 2
        assert data["correct"] == 1
        assert data["remaining"] == 1
        assert data["goal_met"] is False

    def test_today_creates_goal_if_missing(self, api, user):
        api.force_authenticate(user)
        response = api.get("/api/v1/progress/study-goals/today/")
        assert response.status_code == 200
        assert StudyGoal.objects.filter(user=user).exists()

    def test_goal_met_when_target_reached(self, api, user, question_with_options):
        question, options = question_with_options
        StudyGoal.objects.create(user=user, daily_question_target=1)
        record_practice_answer(user=user, question=question, selected_answer=options[1])
        api.force_authenticate(user)
        response = api.get("/api/v1/progress/study-goals/today/")
        assert response.data["goal_met"] is True
        assert response.data["remaining"] == 0
