"""Tests for the study_materials app — permissions and scope rules."""

import pytest
from django.core.exceptions import ValidationError

from study_materials.models import StudyMaterial

pytestmark = pytest.mark.django_db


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
