"""Shared pytest fixtures for the ErSathi backend test suite."""

import pytest
from rest_framework.test import APIClient

from core.models import StudentProfile, User
from questions.models import AnswerOption, Question, QuestionReview
from taxonomy.models import Chapter, Field, Program, Subject, Topic


@pytest.fixture
def user(db):
    """A student account — onboarded AND profile-complete, so the
    contributor-application gate passes in tests that exercise it."""
    u = User.objects.create_user(
        username="student1", email="student1@example.com", password="pass12345"
    )
    StudentProfile.objects.create(
        user=u,
        program=Program.objects.get(code="COMP"),
        first_name="Student",
        last_name="One",
        university="IOE Pulchowk",
        phone="+9779841000001",
    )
    return u


@pytest.fixture
def bare_user(db):
    """Pre-onboarding account — no StudentProfile. Gate tests use this."""
    return User.objects.create_user(
        username="bare1", email="bare1@example.com", password="pass12345"
    )


@pytest.fixture
def staff_user(db):
    """Privileged staff: is_staff AND Content Managers membership.

    Raw is_staff alone no longer grants API privilege — Contributors
    carry it for admin login only.
    """
    from django.contrib.auth.models import Group

    staff = User.objects.create_user(
        username="staff1",
        email="staff1@example.com",
        password="pass12345",
        is_staff=True,
    )
    Group.objects.get_or_create(name="Content Managers")[0].user_set.add(staff)
    return staff


@pytest.fixture
def api(db):
    return APIClient()


@pytest.fixture
def field(db):
    # Reference data comes from the 0002 seed migration — reuse it.
    return Field.objects.get(name="Engineering")


@pytest.fixture
def program(db, field):
    return Program.objects.get(code="COMP")


@pytest.fixture
def student_profile(user):
    return user.student_profile


@pytest.fixture
def subject(db, program):
    s = Subject.objects.create(name="Engineering Mathematics", code="SH401")
    s.programs.add(program)
    return s


@pytest.fixture
def chapter(subject):
    # chapter_number is unique per subject (not globally) in the new taxonomy.
    return Chapter.objects.create(
        subject=subject,
        title="Limits and Continuity",
        chapter_number=1,
        content="<p>content</p>",
        estimated_duration_hours=3,
    )


@pytest.fixture
def topic(db, chapter):
    return Topic.objects.create(chapter=chapter, name="Limits", order=1)


@pytest.fixture
def subject_with_chapter(subject, chapter):
    return subject


@pytest.fixture
def author(db):
    return User.objects.create_user(
        username="author1", email="author1@example.com", password="pass12345"
    )


@pytest.fixture
def reviewer1(db):
    return User.objects.create_user(
        username="reviewer1", email="reviewer1@example.com", password="pass12345"
    )


@pytest.fixture
def reviewer2(db):
    return User.objects.create_user(
        username="reviewer2", email="reviewer2@example.com", password="pass12345"
    )


@pytest.fixture
def question(chapter):
    return Question.objects.create(
        chapter=chapter, text="What is lim x->0 sin(x)/x?", marks=1
    )


@pytest.fixture
def draft_question(chapter, author):
    """A reviewable question with a valid single-best-answer option set."""
    q = Question.objects.create(
        chapter=chapter,
        text="Derivative of x^2?",
        marks=1,
        created_by=author,
    )
    AnswerOption.objects.create(question=q, text="x", position=1)
    AnswerOption.objects.create(question=q, text="2x", is_correct=True, position=2)
    AnswerOption.objects.create(question=q, text="2", position=3)
    AnswerOption.objects.create(question=q, text="x^2", position=4)
    return q


@pytest.fixture
def published_question(draft_question, reviewer1):
    """A question approved by a Content Manager."""
    draft_question.submit_for_review()
    draft_question.record_review(
        reviewer=reviewer1,
        decision=QuestionReview.Decision.APPROVED,
    )
    return draft_question


def _publish(question, reviewer1):
    question.submit_for_review()
    question.record_review(
        reviewer=reviewer1, decision=QuestionReview.Decision.APPROVED
    )
    return question


@pytest.fixture
def published_questions(chapter, author, reviewer1):
    """Three published questions in one chapter — enough for pool draws."""
    questions = []
    for i, text in enumerate(
        ["Published Q1?", "Published Q2?", "Published Q3?"], start=1
    ):
        q = Question.objects.create(
            chapter=chapter, text=text, marks=2, created_by=author
        )
        AnswerOption.objects.create(question=q, text="correct", is_correct=True)
        AnswerOption.objects.create(question=q, text="wrong")
        questions.append(_publish(q, reviewer1))
    return questions


@pytest.fixture
def question_with_options(question):
    options = [
        AnswerOption.objects.create(question=question, text="0", is_correct=False),
        AnswerOption.objects.create(question=question, text="1", is_correct=True),
        AnswerOption.objects.create(question=question, text="inf", is_correct=False),
        AnswerOption.objects.create(question=question, text="e", is_correct=False),
    ]
    return question, options
