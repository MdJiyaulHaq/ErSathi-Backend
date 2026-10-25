"""Tests for the exam engine: sections, pool draws, frozen papers,
retakes, and negative-marking grading."""

from datetime import timedelta
from decimal import Decimal
from unittest.mock import Mock

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from assessments.models import Exam, ExamAttempt, ExamSection, SectionItem, SectionPool
from assessments.serializers import ExamAttemptSerializer
from assessments.views import ExamAttemptViewSet
from core.models import User
from questions.models import AnswerOption, Question

pytestmark = pytest.mark.django_db


@pytest.fixture
def exam(staff_user, published_questions, draft_question):
    """One fixed question + a pool drawing 2 of the 3 published questions.

    draft_question lives in the same chapter but is NOT published — it
    must never reach a paper.
    """
    exam = Exam.objects.create(
        title="Maths Mock 1",
        duration=60,
        pass_score=50,
        created_by=staff_user,
    )
    fixed = ExamSection.objects.create(
        exam=exam,
        title="Compulsory",
        position=1,
        kind=ExamSection.Kind.FIXED,
        shuffle_questions=False,
    )
    SectionItem.objects.create(
        section=fixed, question=published_questions[0], position=1
    )
    pool = ExamSection.objects.create(
        exam=exam, title="Random draws", position=2, kind=ExamSection.Kind.POOL
    )
    rule = SectionPool.objects.create(section=pool, draw_count=2)
    rule.chapters.add(published_questions[0].chapter)
    return exam


class TestFrozenPaper:
    """The paper is drawn once from a seed and never re-drawn."""

    def test_start_freezes_paper(self, user, exam, published_questions):
        attempt = exam.start_attempt(user)

        assert attempt.status == ExamAttempt.Status.IN_PROGRESS
        assert attempt.paper.count() == 3  # 1 fixed + 2 drawn
        assert list(attempt.paper.values_list("slot", flat=True)) == [1, 2, 3]
        # marks frozen from the questions (all 2-mark)
        assert all(item.marks == Decimal("2.00") for item in attempt.paper.all())
        # option order snapshotted
        assert all(len(item.shuffled_option_ids) == 2 for item in attempt.paper.all())
        # deadline derived from duration
        assert attempt.deadline is not None

    def test_drafts_never_drawn(self, user, exam, published_questions, draft_question):
        """The review gate is enforced HERE: only published questions
        can ever land on a paper."""
        attempt = exam.start_attempt(user)
        drawn_ids = set(attempt.paper.values_list("question_id", flat=True))
        assert draft_question.id not in drawn_ids
        assert drawn_ids <= {q.id for q in published_questions}

    def test_paper_immutable_after_bank_grows(
        self, user, exam, author, reviewer1, draft_question
    ):
        attempt = exam.start_attempt(user)
        count_before = attempt.paper.count()

        q_new = Question.objects.create(
            chapter=draft_question.chapter, text="New question?", created_by=author
        )
        AnswerOption.objects.create(question=q_new, text="yes", is_correct=True)
        q_new.submit_for_review()
        q_new.record_review(reviewer=reviewer1, decision="approved")

        assert attempt.paper.count() == count_before

    def test_insufficient_pool_rejects_start(self, user, exam):
        pool_section = exam.sections.get(kind=ExamSection.Kind.POOL)
        pool_section.pools.update(draw_count=5)  # only 3 published exist
        with pytest.raises(ValidationError):
            exam.start_attempt(user)
        # the attempt creation rolled back with the draw
        assert ExamAttempt.objects.count() == 0


class TestStartRules:
    """Windows, attempt caps, and retakes."""

    def test_max_attempts_enforced(self, user, exam):
        exam.start_attempt(user)
        with pytest.raises(ValidationError):
            exam.start_attempt(user)

    def test_retakes_number_attempts(self, user, exam):
        exam.max_attempts = 2
        exam.save()
        first = exam.start_attempt(user)
        first.submit()
        second = exam.start_attempt(user)
        assert (first.attempt_no, second.attempt_no) == (1, 2)

    def test_cannot_start_before_window(self, user, exam):
        exam.opens_at = timezone.now() + timedelta(days=1)
        exam.save()
        with pytest.raises(ValidationError):
            exam.start_attempt(user)

    def test_cannot_start_after_window(self, user, exam):
        exam.closes_at = timezone.now() - timedelta(days=1)
        exam.save()
        with pytest.raises(ValidationError):
            exam.start_attempt(user)


class TestGrading:
    """Answers validate against the frozen paper; scoring follows the
    exam's rule — IOE-style negative marking included."""

    def _wrong_option(self, question):
        return AnswerOption.objects.filter(question=question, is_correct=False).first()

    def test_correct_answer_scores_marks(self, user, exam, published_questions):
        attempt = exam.start_attempt(user)
        fixed = published_questions[0]
        correct = AnswerOption.objects.get(question=fixed, is_correct=True)
        attempt.record_answer(slot=1, selected_option=correct)
        attempt.submit()

        assert attempt.raw_score == Decimal("2.00")
        assert attempt.status == ExamAttempt.Status.COMPLETED

    def test_all_or_nothing_wrong_scores_zero(self, user, exam):
        attempt = exam.start_attempt(user)
        for item in attempt.paper.all():
            attempt.record_answer(
                slot=item.slot, selected_option=self._wrong_option(item.question)
            )
        attempt.submit()
        assert attempt.raw_score == Decimal("0.00")

    def test_negative_marking_deducts_fraction(self, user, exam):
        """IOE entrance: 10% of a question's marks per wrong answer."""
        exam.scoring_rule = Exam.ScoringRule.PARTIAL_NEGATIVE
        exam.save()
        attempt = exam.start_attempt(user)
        for item in attempt.paper.all():
            attempt.record_answer(
                slot=item.slot, selected_option=self._wrong_option(item.question)
            )
        attempt.submit()

        # 3 wrong 2-mark answers * -0.10 fraction = -0.60
        assert attempt.raw_score == Decimal("-0.60")
        assert all(
            item.marks_awarded == Decimal("-0.20") for item in attempt.paper.all()
        )

    def test_unanswered_scores_zero(self, user, exam):
        attempt = exam.start_attempt(user)
        attempt.submit()
        assert attempt.raw_score == Decimal("0.00")
        assert all(item.is_correct is None for item in attempt.paper.all())

    def test_foreign_option_rejected(self, user, exam, published_questions):
        attempt = exam.start_attempt(user)
        stranger = AnswerOption.objects.create(
            question=published_questions[2], text="stranger"
        )
        with pytest.raises(ValidationError):
            attempt.record_answer(slot=1, selected_option=stranger)

    def test_unknown_slot_rejected(self, user, exam):
        attempt = exam.start_attempt(user)
        with pytest.raises(ValidationError):
            attempt.record_answer(slot=99, selected_option=None)

    def test_cannot_answer_after_submit(self, user, exam, published_questions):
        attempt = exam.start_attempt(user)
        attempt.submit()
        correct = AnswerOption.objects.get(
            question=published_questions[0], is_correct=True
        )
        with pytest.raises(ValidationError):
            attempt.record_answer(slot=1, selected_option=correct)

    def test_cannot_submit_twice(self, user, exam):
        attempt = exam.start_attempt(user)
        attempt.submit()
        with pytest.raises(ValidationError):
            attempt.submit()

    def test_tutor_mode_reveals_correctness(self, user, exam, published_questions):
        attempt = exam.start_attempt(user, mode=Exam.FeedbackMode.TUTOR)
        correct = AnswerOption.objects.get(
            question=published_questions[0], is_correct=True
        )
        _, is_correct = attempt.record_answer(slot=1, selected_option=correct)
        assert is_correct is True

    def test_scores_not_client_writable(self):
        """Trust boundary: grading fields are read-only."""
        serializer = ExamAttemptSerializer(
            data={"raw_score": "100", "status": "completed"}
        )
        serializer.is_valid()
        assert "raw_score" not in serializer.validated_data
        assert "status" not in serializer.validated_data


class TestAttemptAPI:
    """The student flow over HTTP: start -> answer -> submit."""

    def test_full_flow(self, api, user, exam, published_questions):
        api.force_authenticate(user)

        response = api.post(f"/api/v1/assessments/exams/{exam.pk}/start/")
        assert response.status_code == 201
        attempt = response.data
        assert attempt["status"] == "in_progress"
        assert len(attempt["paper"]) == 3

        # options expose only id and text — never the answer key
        for item in attempt["paper"]:
            for option in item["options"]:
                assert set(option) == {"id", "text"}

        attempt_id = attempt["id"]
        correct = AnswerOption.objects.get(
            question=published_questions[0], is_correct=True
        )
        answered = api.post(
            f"/api/v1/assessments/exams/{exam.pk}/attempts/{attempt_id}/answer/",
            {"slot": 1, "selected_option": correct.id},
            format="json",
        )
        assert answered.status_code == 200
        assert "is_correct" not in answered.data  # timed mode: no spoiler

        submitted = api.post(
            f"/api/v1/assessments/exams/{exam.pk}/attempts/{attempt_id}/submit/"
        )
        assert submitted.status_code == 200
        assert submitted.data["raw_score"] == "2.00"
        assert submitted.data["status"] == "completed"

    def test_student_sees_only_own_attempts(
        self, api, user, exam, staff_user, published_questions
    ):
        other = User.objects.create_user(
            username="student2", email="s2@example.com", password="pass12345"
        )
        exam.start_attempt(user)
        exam.start_attempt(other)

        api.force_authenticate(user)
        response = api.get(f"/api/v1/assessments/exams/{exam.pk}/attempts/")
        assert response.status_code == 200
        assert response.data["count"] == 1  # own attempt only

    def test_attempts_scoped_to_exam(self, user, exam, staff_user, published_questions):
        """Regression: nested attempts used to ignore exam_pk."""
        other = Exam.objects.create(
            title="Other Exam", duration=30, created_by=staff_user
        )
        s = ExamSection.objects.create(
            exam=other, title="F", position=1, kind=ExamSection.Kind.FIXED
        )
        SectionItem.objects.create(
            section=s, question=published_questions[0], position=1
        )
        mine = exam.start_attempt(user)
        other.start_attempt(user)

        view = ExamAttemptViewSet()
        view.kwargs = {"exam_pk": exam.pk}
        view.request = Mock(user=user)
        qs = view.get_queryset()
        assert set(qs) == {mine}


class TestExplanationReveal:
    """Paper explanations follow the same reveal gate as correct_option —
    hidden while grading is hidden so they can't leak the answer."""

    def test_timed_hides_explanation_pre_submit(self, user, exam):
        attempt = exam.start_attempt(user)
        data = ExamAttemptSerializer(attempt).data
        assert all(q["explanation"] is None for q in data["paper"])

    def test_timed_reveals_explanation_post_submit(
        self, user, exam, published_questions
    ):
        published_questions[0].explanation = "Because the limit works out."
        published_questions[0].save(update_fields=["explanation"])

        attempt = exam.start_attempt(user)
        attempt.submit()

        data = ExamAttemptSerializer(attempt).data
        by_qid = {q["question_id"]: q for q in data["paper"]}
        assert (
            by_qid[published_questions[0].pk]["explanation"]
            == "Because the limit works out."
        )

    def test_tutor_reveals_explanation_on_answer(
        self, api, user, exam, published_questions
    ):
        """Tutor reveal rides the answer RESPONSE (item.is_correct stays
        null until submit) — same channel as correct_option."""
        published_questions[0].explanation = "expl"
        published_questions[0].save(update_fields=["explanation"])

        api.force_authenticate(user)
        res = api.post(f"/api/v1/assessments/exams/{exam.pk}/start/", {"mode": "tutor"})
        attempt_id = res.data["id"]

        correct = AnswerOption.objects.get(
            question=published_questions[0], is_correct=True
        )
        res = api.post(
            f"/api/v1/assessments/exams/{exam.pk}/attempts/{attempt_id}/answer/",
            {"slot": 1, "selected_option": correct.pk},
        )
        assert res.status_code == 200
        assert res.data["is_correct"] is True
        assert res.data["explanation"] == "expl"

    def test_blank_explanation_serializes_null(self, user, exam, published_questions):
        """A question without an explanation must still expose the key —
        null, not missing — so the frontend can rely on the field."""
        attempt = exam.start_attempt(user)
        attempt.submit()
        data = ExamAttemptSerializer(attempt).data
        assert all("explanation" in q for q in data["paper"])
        assert any(q["explanation"] is None for q in data["paper"])
