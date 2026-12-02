"""Student-facing queryset scoping — the materials catalog is global
content by design, but two things must not leak: inactive rows and
program-scoped materials (syllabi) for programs the student isn't in.
Privileged users keep the full, filterable catalog for curation."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from engagement.models import BookmarkedItem
from study_materials.models import StudyMaterial
from taxonomy.models import Program

pytestmark = pytest.mark.django_db

LIST_URL = reverse("study-materials-list")


def make_syllabus(program) -> StudyMaterial:
    return StudyMaterial.objects.create(
        title=f"{program.code} syllabus",
        material_type=StudyMaterial.MaterialType.SYLLABUS,
        program=program,
        external_url=f"https://example.com/{program.code}-syllabus.pdf",
    )


class TestInactiveScoping:
    def test_inactive_hidden_from_students(self, api, user, material):
        material.is_active = False
        material.save()

        api.force_authenticate(user)
        assert api.get(LIST_URL).data["results"] == []
        # The opt-in filter can't smuggle it back — the queryset is
        # already cut before filterset params apply.
        assert api.get(f"{LIST_URL}?is_active=false").data["results"] == []

    def test_privileged_sees_inactive(self, api, staff_user, material):
        material.is_active = False
        material.save()

        api.force_authenticate(staff_user)
        assert len(api.get(LIST_URL).data["results"]) == 1


class TestProgramScoping:
    def test_foreign_program_syllabus_hidden(self, api, user, program, field):
        own = make_syllabus(program)  # COMP — the student's program
        other = Program.objects.create(name="MBBS", code="MBBS", field=field)
        foreign = make_syllabus(other)

        api.force_authenticate(user)
        ids = {r["id"] for r in api.get(LIST_URL).data["results"]}
        assert own.id in ids
        assert foreign.id not in ids

    def test_chapter_and_subject_materials_stay_shared(
        self, api, user, chapter, subject, program, field
    ):
        """Subject-scoped materials intentionally share across all
        programs that cross-list the subject — scope them out would
        hide shared content, which is not what the program check does."""
        other = Program.objects.create(name="MBBS", code="MBBS", field=field)
        subject.programs.add(other)
        chapter_m = StudyMaterial.objects.create(
            title="Limits sheet",
            material_type=StudyMaterial.MaterialType.NOTE,
            chapter=chapter,
            external_url="https://example.com/limits.pdf",
        )
        subject_m = StudyMaterial.objects.create(
            title="Formula sheet",
            material_type=StudyMaterial.MaterialType.NOTE,
            subject=subject,
            external_url="https://example.com/formulas.pdf",
        )

        api.force_authenticate(user)
        ids = {r["id"] for r in api.get(LIST_URL).data["results"]}
        assert chapter_m.id in ids
        assert subject_m.id in ids

    def test_privileged_sees_all_programs(self, api, staff_user, program, field):
        other = Program.objects.create(name="MBBS", code="MBBS", field=field)
        foreign = make_syllabus(other)

        api.force_authenticate(staff_user)
        ids = {r["id"] for r in api.get(LIST_URL).data["results"]}
        assert foreign.id in ids


def test_list_includes_bookmark_ids_with_one_bookmark_lookup(api, user, chapter):
    materials = [
        StudyMaterial.objects.create(
            title=f"Bookmark state {index}",
            material_type=StudyMaterial.MaterialType.NOTE,
            chapter=chapter,
            external_url=f"https://example.com/bookmark-{index}",
        )
        for index in range(5)
    ]
    bookmarks = [
        BookmarkedItem.objects.create(user=user, study_material=material)
        for material in materials[:2]
    ]
    api.force_authenticate(user)

    with CaptureQueriesContext(connection) as queries:
        response = api.get(f"{LIST_URL}?page_size=100")

    bookmark_queries = [
        query
        for query in queries.captured_queries
        if 'FROM "engagement_bookmarkeditem"' in query["sql"]
    ]
    ids_by_material = {
        row["id"]: row["bookmark_id"] for row in response.data["results"]
    }
    assert len(bookmark_queries) == 1
    assert len(response.data["results"]) == len(materials)
    assert ids_by_material[materials[0].id] == str(bookmarks[0].pk)
    assert ids_by_material[materials[1].id] == str(bookmarks[1].pk)
    assert ids_by_material[materials[2].id] is None
