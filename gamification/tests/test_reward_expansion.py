"""Regression coverage for the expanded reward surface.

Contribution-side: confirmed flags, published materials, approved role
applications, the Reviewer milestone badge.
Study-side: practice sessions, completed exams, streak milestones.
"""

from datetime import timedelta

import pytest
from django.utils import timezone

from assessments.models import Exam, ExamAttempt
from core.models import RoleApplication
from engagement.models import FlaggedItem
from gamification.models import Point, Streak, UserBadge
from gamification.services import touch_streak
from progress.models import PracticeSession, QuestionAttempt
from questions.models import Question, QuestionReview
from study_materials.models import StudyMaterial


def _publish(question, reviewer):
    question.submit_for_review()
    question.record_review(reviewer=reviewer, decision=QuestionReview.Decision.APPROVED)


@pytest.mark.django_db
class TestEngagementRewards:
    def test_resolved_flag_pays_the_flagger(self, user, published_question, reviewer1):
        flag = FlaggedItem.objects.create(
            user=user,
            question=published_question,
            reason="other",
            detail="Answer B is marked correct but it should be C",
        )
        flag.status = FlaggedItem.Status.RESOLVED
        flag.resolved_by = reviewer1
        flag.save()

        point = Point.objects.get(
            user=user,
            type=Point.PointType.CONTRIBUTION,
            flagged_item=flag,
        )
        assert point.value == 10

    def test_dismissed_flag_pays_nothing(self, user, published_question, reviewer1):
        """No farming points by spamming bogus flags."""
        flag = FlaggedItem.objects.create(
            user=user, question=published_question, reason="other"
        )
        flag.status = FlaggedItem.Status.DISMISSED
        flag.resolved_by = reviewer1
        flag.save()

        assert not Point.objects.filter(user=user, flagged_item=flag).exists()

    def test_resolved_flag_awards_once(self, user, published_question, reviewer1):
        """A re-save of the resolved row can't double-pay."""
        flag = FlaggedItem.objects.create(
            user=user, question=published_question, reason="other"
        )
        flag.status = FlaggedItem.Status.RESOLVED
        flag.resolved_by = reviewer1
        flag.save()
        flag.save(update_fields=["status"])
        flag.refresh_from_db()
        flag.save()

        assert Point.objects.filter(user=user, flagged_item=flag).count() == 1

    def test_material_publish_pays_the_creator(self, user, chapter):
        material = StudyMaterial.objects.create(
            title="Limits formula sheet",
            material_type="note",
            chapter=chapter,
            external_url="https://example.com/sheet.pdf",
            created_by=user,
        )

        point = Point.objects.get(
            user=user,
            type=Point.PointType.CONTRIBUTION,
            study_material=material,
        )
        assert point.value == 20

    def test_role_approval_pays_the_applicant(self, user):
        application = RoleApplication.objects.create(
            user=user, target_role="contributor"
        )
        application.status = RoleApplication.Status.APPROVED
        application.save()

        point = Point.objects.get(
            user=user,
            type=Point.PointType.BONUS,
            role_application=application,
        )
        assert point.value == 20

    def test_pending_and_rejected_applications_pay_nothing(self, user):
        RoleApplication.objects.create(user=user, target_role="contributor")
        rejected = RoleApplication.objects.create(
            user=user, target_role="content_manager"
        )
        rejected.status = RoleApplication.Status.REJECTED
        rejected.save()

        assert not Point.objects.filter(user=user).exists()

    def test_ten_reviews_earn_the_reviewer_badge(self, chapter, author, reviewer1):
        for i in range(10):
            _publish(
                Question.objects.create(
                    chapter=chapter,
                    text=f"Draft {i}?",
                    marks=2,
                    created_by=author,
                ),
                reviewer1,
            )

        assert UserBadge.objects.filter(user=reviewer1, badge__name="Reviewer").exists()

    def test_nine_reviews_do_not_earn_the_badge(self, chapter, author, reviewer1):
        for i in range(9):
            _publish(
                Question.objects.create(
                    chapter=chapter,
                    text=f"Draft {i}?",
                    marks=2,
                    created_by=author,
                ),
                reviewer1,
            )

        assert not UserBadge.objects.filter(user=reviewer1).exists()


@pytest.mark.django_db
class TestStudyRewards:
    def test_completed_session_pays_per_correct(
        self, user, chapter, published_questions
    ):
        session = PracticeSession.objects.create(user=user, question_count=2)
        for question in published_questions[:2]:
            QuestionAttempt.objects.create(
                user=user,
                session=session,
                question=question,
                selected_answer=question.options.get(is_correct=True),
                is_correct=True,
                source="practice",
            )
        session.finish()

        point = Point.objects.get(
            user=user,
            type=Point.PointType.PRACTICE,
            practice_session=session,
        )
        assert point.value == 4  # 2 correct * +2

    def test_session_awards_once(self, user, published_questions):
        """Re-saving a completed session can't double-pay."""
        session = PracticeSession.objects.create(user=user, question_count=1)
        QuestionAttempt.objects.create(
            user=user,
            session=session,
            question=published_questions[0],
            selected_answer=published_questions[0].options.get(is_correct=True),
            is_correct=True,
            source="practice",
        )
        session.finish()
        session.save()

        assert Point.objects.filter(user=user, practice_session=session).count() == 1

    def test_abandoned_session_pays_nothing(self, user):
        session = PracticeSession.objects.create(user=user, question_count=5)
        session.finish(status=PracticeSession.Status.ABANDONED)

        assert not Point.objects.filter(user=user).exists()

    def test_completed_exam_pays_flat_bonus(self, user, staff_user):
        exam = Exam.objects.create(
            title="Mock",
            duration=30,
            pass_score=40,
            created_by=staff_user,
        )
        attempt = ExamAttempt.objects.create(user=user, exam=exam, seed=1)
        attempt.status = ExamAttempt.Status.COMPLETED
        attempt.save()

        point = Point.objects.get(
            user=user, type=Point.PointType.EXAM, exam_attempt=attempt
        )
        assert point.value == 25

    def test_streak_milestone_pays_bonus(self, user):
        streak, _ = Streak.objects.get_or_create(user=user)
        streak.current_count = 6
        streak.last_active_date = timezone.localdate() - timedelta(days=1)
        streak.save()

        touch_streak(user)

        point = Point.objects.get(user=user, type=Point.PointType.BONUS)
        assert point.value == 10
        assert "7-day" in point.reason

    def test_streak_below_milestone_pays_nothing(self, user):
        streak, _ = Streak.objects.get_or_create(user=user)
        streak.current_count = 5
        streak.last_active_date = timezone.localdate() - timedelta(days=1)
        streak.save()

        touch_streak(user)

        assert not Point.objects.filter(user=user).exists()
