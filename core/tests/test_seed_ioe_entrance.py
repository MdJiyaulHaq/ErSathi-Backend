import pytest
from django.core.management import call_command

from questions.models import Question
from taxonomy.models import Chapter, Field, Program, Subject, Topic

pytestmark = pytest.mark.django_db


def test_seed_ioe_entrance_creates_official_syllabus_idempotently():
    call_command("seed_ioe_entrance")
    call_command("seed_ioe_entrance")

    engineering = Field.objects.get(name="Engineering")
    active_programs = Program.objects.filter(field=engineering, is_active=True)
    assert active_programs.count() == 12
    assert set(active_programs.values_list("name", flat=True)) == {
        "Civil Engineering",
        "Architecture",
        "Electrical Engineering",
        "Electronics Communication & Information Engineering",
        "Mechanical Engineering",
        "Computer Engineering",
        "Aerospace Engineering",
        "Agriculture Engineering",
        "Industrial Engineering",
        "Geomatics Engineering",
        "Automobile Engineering",
        "Chemical Engineering",
    }

    assert Subject.objects.count() == 4
    assert Chapter.objects.count() == 20
    assert Topic.objects.count() == 91
    assert set(Subject.objects.values_list("name", flat=True)) == {
        "Mathematics",
        "Physics",
        "Chemistry",
        "English",
    }
    assert all(subject.programs.count() == 12 for subject in Subject.objects.all())
    assert Question.objects.count() == 0
