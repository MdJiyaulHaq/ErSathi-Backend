"""Filtering, search, ordering, pagination, and detail-scoping contract
for /study-materials/ — the behaviors the materials page builds on:
subject union semantics, chapter/type/subject filters, title+description
search, created_at ordering, cursor pagination, and retrieve() honoring
the same student scoping as list()."""

import pytest
from django.urls import reverse

from study_materials.models import StudyMaterial
from taxonomy.models import Chapter, Subject

pytestmark = pytest.mark.django_db

LIST_URL = reverse("study-materials-list")


def detail_url(pk):
    return reverse("study-materials-detail", kwargs={"pk": pk})


def make_material(**kw):
    defaults = {
        "material_type": StudyMaterial.MaterialType.NOTE,
        "external_url": "https://example.com/m.pdf",
    }
    defaults.update(kw)
    return StudyMaterial.objects.create(**defaults)


@pytest.fixture
def other_chapter(subject):
    return Chapter.objects.create(
        subject=subject,
        title="Differentiation",
        chapter_number=2,
        content="<p>c</p>",
        estimated_duration_hours=2,
    )


@pytest.fixture
def other_subject(program):
    s = Subject.objects.create(name="Physics", code="PH101")
    s.programs.add(program)
    return s


class TestSubjectFilterUnion:
    """`?subject=N` must match subject-scoped materials AND chapter
    materials under that subject — the browse UI filters by subject
    without hiding chapter-level content underneath it."""

    def test_union_includes_chapter_materials(self, api, user, subject, other_chapter):
        sub_scoped = make_material(title="sub", subject=subject)
        ch_scoped = make_material(title="ch", chapter=other_chapter)

        api.force_authenticate(user)
        ids = {
            r["id"] for r in api.get(f"{LIST_URL}?subject={subject.id}").data["results"]
        }
        assert ids == {sub_scoped.id, ch_scoped.id}

    def test_excludes_other_subjects(
        self, api, user, subject, other_subject, other_chapter
    ):
        make_material(title="in", chapter=other_chapter)
        make_material(title="out", subject=other_subject)

        api.force_authenticate(user)
        res = api.get(f"{LIST_URL}?subject={subject.id}").data["results"]
        assert [r["title"] for r in res] == ["in"]


class TestExactFilters:
    def test_chapter(self, api, user, subject, chapter, other_chapter):
        want = make_material(title="want", chapter=chapter)
        make_material(title="nope", chapter=other_chapter)

        api.force_authenticate(user)
        res = api.get(f"{LIST_URL}?chapter={chapter.id}").data["results"]
        assert [r["id"] for r in res] == [want.id]

    def test_material_type(self, api, user, chapter):
        note = make_material(title="n", material_type="NOTE", chapter=chapter)
        make_material(title="v", material_type="VIDEO", chapter=chapter)

        api.force_authenticate(user)
        res = api.get(f"{LIST_URL}?material_type=NOTE").data["results"]
        assert [r["id"] for r in res] == [note.id]

    def test_program_exact_within_scope(self, api, user, program, field):
        """Students can pass ?program= for their own program — the
        scoped queryset still keeps foreign programs out."""
        from taxonomy.models import Program

        own = make_material(title="own", material_type="SYLLABUS", program=program)
        other_p = Program.objects.create(name="BBA", code="BBA", field=field)
        make_material(title="foreign", material_type="SYLLABUS", program=other_p)

        api.force_authenticate(user)
        res = api.get(f"{LIST_URL}?program={program.id}").data["results"]
        assert [r["id"] for r in res] == [own.id]
        # And asking for a foreign program id directly yields nothing.
        assert api.get(f"{LIST_URL}?program={other_p.id}").data["results"] == []


class TestSearch:
    def test_title_and_description(self, api, user, chapter):
        by_title = make_material(title="calculus handbook", chapter=chapter)
        by_desc = make_material(
            title="sheet", description="covers calculus limits", chapter=chapter
        )
        make_material(title="unrelated", description="nope", chapter=chapter)

        api.force_authenticate(user)
        ids = {r["id"] for r in api.get(f"{LIST_URL}?search=calculus").data["results"]}
        assert ids == {by_title.id, by_desc.id}

    def test_composes_with_type(self, api, user, chapter):
        hit = make_material(title="target", material_type="NOTE", chapter=chapter)
        make_material(title="target", material_type="VIDEO", chapter=chapter)

        api.force_authenticate(user)
        res = api.get(f"{LIST_URL}?search=target&material_type=NOTE").data["results"]
        assert [r["id"] for r in res] == [hit.id]


class TestOrderingAndPagination:
    def test_default_newest_first(self, api, user, chapter):
        old = make_material(title="old", chapter=chapter)
        old.created_at = old.created_at.replace(year=2020)
        old.save(update_fields=["created_at"])
        new = make_material(title="new", chapter=chapter)

        api.force_authenticate(user)
        titles = [r["title"] for r in api.get(LIST_URL).data["results"]]
        assert titles.index("new") < titles.index("old")
        assert new.id > old.id  # sanity

    def test_ordering_param(self, api, user, chapter):
        a = make_material(title="a", chapter=chapter)
        b = make_material(title="b", chapter=chapter)

        api.force_authenticate(user)
        ids = [
            r["id"] for r in api.get(f"{LIST_URL}?ordering=created_at").data["results"]
        ]
        assert ids.index(a.id) < ids.index(b.id)

    def test_pagination_pages_through(self, api, user, chapter):
        for i in range(3):
            make_material(title=f"m{i}", chapter=chapter)

        api.force_authenticate(user)
        p1 = api.get(f"{LIST_URL}?page_size=2").data
        assert p1["count"] == 3 and len(p1["results"]) == 2 and p1["next"]
        p2 = api.get(p1["next"]).data
        assert len(p2["results"]) == 1 and p2["next"] is None
        seen = {r["id"] for r in p1["results"]} | {r["id"] for r in p2["results"]}
        assert len(seen) == 3


class TestRetrieveScoping:
    """detail() must honor the same student queryset as list() — an
    inactive or foreign-program material is a 404, not a leak."""

    def test_inactive_detail_404_for_student(self, api, user, material):
        material.is_active = False
        material.save()

        api.force_authenticate(user)
        assert api.get(detail_url(material.id)).status_code == 404

    def test_inactive_detail_200_for_privileged(self, api, staff_user, material):
        material.is_active = False
        material.save()

        api.force_authenticate(staff_user)
        assert api.get(detail_url(material.id)).status_code == 200

    def test_foreign_program_detail_404(self, api, user, field):
        from taxonomy.models import Program

        other = Program.objects.create(name="MBBS", code="MBBS", field=field)
        foreign = make_material(
            material_type="SYLLABUS", program=other, title="foreign"
        )

        api.force_authenticate(user)
        assert api.get(detail_url(foreign.id)).status_code == 404

    def test_profileless_student_sees_only_shared(
        self, api, bare_user, program, chapter
    ):
        """No StudentProfile → program_id=None → program-scoped rows
        are out, shared rows still in."""
        shared = make_material(title="shared", chapter=chapter)
        make_material(material_type="SYLLABUS", program=program, title="syl")

        api.force_authenticate(bare_user)
        ids = {r["id"] for r in api.get(LIST_URL).data["results"]}
        assert shared.id in ids and len(ids) == 1


class TestReadFields:
    """The chips on the material card are serializer conveniences —
    pin them so a regression there shows up here."""

    def test_chapter_material_resolves_subject_title(
        self, api, user, material, chapter
    ):
        api.force_authenticate(user)
        r = api.get(detail_url(material.id)).data
        assert r["subject_title"] == chapter.subject.name
        assert r["chapter_title"] == chapter.title
        assert r["program_title"] is None

    def test_extension_and_file_name(self, api, user, program):
        # has_source CHECK rejects both-empty rows — create with the
        # URL first, then attach a file name (serializer only reads it).
        m = make_material(material_type="SYLLABUS", program=program)
        m.file.name = "study_materials/guide.PDF"
        m.save(update_fields=["file"])

        api.force_authenticate(user)
        r = api.get(detail_url(m.id)).data
        assert r["file_name"] == "guide.PDF"
        assert r["extension"] == "pdf"
        assert r["program_title"] == program.name
