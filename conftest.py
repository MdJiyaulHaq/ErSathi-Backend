"""Shared pytest fixtures for the ErSathi backend test suite."""

import pytest

from core.models import StudentProfile, User
from disciplines.models import Discipline
from questions.models import AnswerOption, Question
from subjects.models import Chapter, Subject


@pytest.fixture
def user(db):
    return User.objects.create_user(
        username="student1", email="student1@example.com", password="pass12345"
    )


@pytest.fixture
def staff_user(db):
    return User.objects.create_user(
        username="staff1",
        email="staff1@example.com",
        password="pass12345",
        is_staff=True,
    )


@pytest.fixture
def discipline(db):
    # name is restricted to DisciplineChoices values
    return Discipline.objects.create(name="COMP")


@pytest.fixture
def student_profile(user, discipline):
    return StudentProfile.objects.create(user=user, program=discipline)


@pytest.fixture
def subject(db, discipline):
    s = Subject.objects.create(name="Engineering Mathematics", code="SH401")
    s.disciplines.add(discipline)
    return s


@pytest.fixture
def chapter(subject):
    # NOTE: chapter_number is globally unique until the deferred DB fix lands —
    # keep numbers distinct across tests.
    return Chapter.objects.create(
        subject=subject,
        title="Limits and Continuity",
        chapter_number=101,
        content="<p>content</p>",
        estimated_duration_hours=3,
    )


@pytest.fixture
def question(chapter, subject):
    return Question.objects.create(
        subject=subject, chapter=chapter, text="What is lim x->0 sin(x)/x?", marks=1
    )


@pytest.fixture
def question_with_options(question):
    options = [
        AnswerOption.objects.create(question=question, text="0", is_correct=False),
        AnswerOption.objects.create(question=question, text="1", is_correct=True),
        AnswerOption.objects.create(question=question, text="inf", is_correct=False),
        AnswerOption.objects.create(question=question, text="e", is_correct=False),
    ]
    return question, options
