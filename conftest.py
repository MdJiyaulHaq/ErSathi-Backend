"""Shared pytest fixtures for the ErSathi backend test suite."""

import pytest
from rest_framework.test import APIClient

from core.models import StudentProfile, User
from questions.models import AnswerOption, Question
from taxonomy.models import Chapter, Field, Program, Subject, Topic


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
def student_profile(user, program):
    return StudentProfile.objects.create(user=user, program=program)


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
