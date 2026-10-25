"""Tests for the study_materials app — permissions and scope rules."""

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from study_materials.models import StudyMaterial

pytestmark = pytest.mark.django_db

LIST_URL = reverse("study-materials-list")


@pytest.fixture
def material(chapter, user):
    return StudyMaterial.objects.create(
        title="Limits formula sheet",
        material_type=StudyMaterial.MaterialType.NOTE,
        chapter=chapter,
        external_url="https://example.com/sheet.pdf",
        created_by=user,
    )


class TestPermissions:
    """IsContentManagerOrReadOnly — anyone signed in reads, only
    privileged users write."""

    def test_anonymous_cannot_list(self, api):
        assert api.get(LIST_URL).status_code == 401

    def test_student_can_list_and_retrieve(self, api, user, material):
        api.force_authenticate(user)
        listing = api.get(LIST_URL)
        assert listing.status_code == 200
        detail = api.get(reverse("study-materials-detail", args=[material.pk]))
        assert detail.status_code == 200
        assert detail.data["title"] == "Limits formula sheet"

    def test_student_cannot_create(self, api, user, chapter):
        api.force_authenticate(user)
        r = api.post(
            LIST_URL,
            {
                "title": "Nope",
                "chapter": chapter.pk,
                "external_url": "https://example.com/x.pdf",
            },
        )
        assert r.status_code == 403

    def test_staff_creates_with_created_by(self, api, staff_user, chapter):
        api.force_authenticate(staff_user)
        r = api.post(
            LIST_URL,
            {
                "title": "Official notes",
                "material_type": "NOTE",
                "chapter": chapter.pk,
                "external_url": "https://example.com/notes.pdf",
            },
        )
        assert r.status_code == 201
        m = StudyMaterial.objects.get(title="Official notes")
        assert m.created_by == staff_user


class TestScopeValidation:
    """clean() — exactly one scope, syllabus↔program, file or URL."""

    def _material(self, **overrides):
        m = StudyMaterial(
            title="x",
            external_url="https://example.com/x.pdf",
            **overrides,
        )
        return m

    def test_requires_exactly_one_scope(self, chapter, subject):
        with pytest.raises(ValidationError):
            self._material(chapter=chapter, subject=subject).full_clean()
        with pytest.raises(ValidationError):
            self._material().full_clean()

    def test_syllabus_requires_program(self, program, chapter):
        with pytest.raises(ValidationError):
            self._material(
                material_type=StudyMaterial.MaterialType.SYLLABUS,
                chapter=chapter,
            ).full_clean()
        # program-scoped syllabus is valid
        self._material(
            material_type=StudyMaterial.MaterialType.SYLLABUS,
            program=program,
        ).full_clean()

    def test_non_syllabus_rejects_program(self, program):
        with pytest.raises(ValidationError):
            self._material(program=program).full_clean()

    def test_needs_file_or_url(self, chapter):
        m = StudyMaterial(title="x", chapter=chapter)
        with pytest.raises(ValidationError):
            m.full_clean()
