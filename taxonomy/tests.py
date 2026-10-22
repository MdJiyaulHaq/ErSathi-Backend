"""Tests for the domain-agnostic taxonomy app."""

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from taxonomy.models import Chapter, Field, Program, Subject, Topic

pytestmark = pytest.mark.django_db


class TestTaxonomyTree:
    """Field → Program → Subject → Chapter → Topic as pure data rows."""

    def test_programs_are_rows_not_enum(self):
        """Any program name can be created — no code enum to edit."""
        engineering = Field.objects.get(name="Engineering")
        medical = Field.objects.create(name="Medical")
        Program.objects.create(field=medical, name="MBBS", code="MBBS")
        Program.objects.create(field=medical, name="BDS", code="BDS")
        assert Program.objects.filter(field__name="Medical").count() == 2
        # the seeded engineering programs are present too
        assert Program.objects.filter(field=engineering).count() >= 14

    def test_subject_cross_listed_across_programs(self):
        """One subject can serve engineering AND medical programs."""
        medical = Field.objects.create(name="Health Sciences")
        program = Program.objects.create(field=medical, name="Nursing", code="NUR")
        subject = Subject.objects.create(name="Engineering Mathematics", code="SH401")
        subject.programs.add(program)
        assert program.subjects.count() == 1
        assert subject.programs.count() == 1

    def test_chapter_number_unique_per_subject(self):
        """Regression: chapter 1 must exist in BOTH subjects.

        The old model had a field-level unique=True making numbering
        global — chapter 1 could exist once in the whole platform.
        """
        s1 = Subject.objects.create(name="Physics", code="PH101")
        s2 = Subject.objects.create(name="Chemistry", code="CH101")
        Chapter.objects.create(
            subject=s1,
            title="Mechanics",
            chapter_number=1,
            content="x",
            estimated_duration_hours=2,
        )
        Chapter.objects.create(
            subject=s2,
            title="Atomic Structure",
            chapter_number=1,
            content="x",
            estimated_duration_hours=2,
        )
        assert Chapter.objects.count() == 2

        with pytest.raises(Exception):
            Chapter.objects.create(
                subject=s1,
                title="Waves",
                chapter_number=1,
                content="x",
                estimated_duration_hours=2,
            )

    def test_topic_leaf_under_chapter(self):
        subject = Subject.objects.create(name="Physics", code="PH101")
        chapter = Chapter.objects.create(
            subject=subject,
            title="Mechanics",
            chapter_number=1,
            content="x",
            estimated_duration_hours=2,
        )
        t1 = Topic.objects.create(chapter=chapter, name="Newton's Laws", order=1)
        Topic.objects.create(chapter=chapter, name="Friction", order=2)
        assert chapter.topics.count() == 2
        assert list(chapter.topics.values_list("name", flat=True)) == [
            "Newton's Laws",
            "Friction",
        ]
        assert t1.subject == subject

        with pytest.raises(Exception):
            # duplicate topic name within same chapter rejected
            Topic.objects.create(chapter=chapter, name="Newton's Laws", order=3)

    def test_prerequisite_cycle_rejected(self):
        """A subject must never transitively require itself."""
        a = Subject.objects.create(name="Subject A", code="A101")
        b = Subject.objects.create(name="Subject B", code="B101")
        c = Subject.objects.create(name="Subject C", code="C101")
        a.prerequisites.add(b)
        b.prerequisites.add(c)
        # c → a would close the cycle a → b → c → a
        c.prerequisites.add(a)
        with pytest.raises(ValidationError):
            c.clean()

    def test_slugs_auto_generated(self):
        field = Field.objects.create(name="Arts")
        program = Program.objects.create(
            field=field, name="Fine Arts", code="FA101"
        )
        subject = Subject.objects.create(name="Engineering Mathematics", code="SH401")
        assert field.slug == "arts"
        assert program.slug == "fine-arts"
        assert subject.slug == "engineering-mathematics"


class TestTaxonomyAPI:
    """Nested routes scope chapters to subjects and topics to chapters."""

    def test_chapters_scoped_to_subject(self, api, staff_user, subject_with_chapter):
        other_subject = Subject.objects.create(name="Other", code="XX999")
        api.force_authenticate(staff_user)
        response = api.get(
            reverse(
                "subject-chapters-list",
                kwargs={"subject_pk": subject_with_chapter.pk},
            )
        )
        assert response.status_code == 200
        assert response.data["count"] == 1
        assert response.data["results"][0]["title"] == "Limits and Continuity"
        assert other_subject.chapters.count() == 0

    def test_topics_scoped_to_chapter(self, api, staff_user, subject_with_chapter):
        chapter = subject_with_chapter.chapters.first()
        Topic.objects.create(chapter=chapter, name="Newton's Laws", order=1)
        api.force_authenticate(staff_user)
        response = api.get(
            reverse(
                "chapter-topics-list",
                kwargs={
                    "subject_pk": subject_with_chapter.pk,
                    "chapter_pk": chapter.pk,
                },
            )
        )
        assert response.status_code == 200
        assert response.data["count"] == 1
        assert response.data["results"][0]["name"] == "Newton's Laws"
