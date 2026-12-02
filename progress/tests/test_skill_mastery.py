"""Tests for the progress app: practice flow, mastery, spaced repetition."""

import pytest

from progress.models import SkillMastery
from progress.services import record_practice_answer

pytestmark = pytest.mark.django_db


class TestSkillMastery:
    """Khan-style derived levels: 20 points per correct, thresholds
    attempted(1) / familiar(50) / proficient(80) / mastered(100)."""

    def test_mastery_updates_on_topic_questions(
        self, user, question_with_options, topic
    ):
        question, options = question_with_options
        question.topic = topic
        question.save()

        record_practice_answer(user=user, question=question, selected_answer=options[1])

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
        record_practice_answer(user=user, question=question, selected_answer=options[1])
        assert SkillMastery.objects.filter(user=user).count() == 0
