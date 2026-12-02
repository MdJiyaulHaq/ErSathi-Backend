"""Tests for the study_materials app — permissions and scope rules."""

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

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


class TestScopeConstraints:
    """The DB-level mirror of the clean() rules — raw ORM writes
    bypass full_clean() but not the CHECK constraints."""

    def _assert_rejected(self, **overrides):
        with pytest.raises(IntegrityError):
            with transaction.atomic():
                StudyMaterial.objects.create(title="x", **overrides)

    def test_db_rejects_no_scope(self):
        self._assert_rejected(external_url="https://example.com/x.pdf")

    def test_db_rejects_two_scopes(self, chapter, subject):
        self._assert_rejected(
            chapter=chapter,
            subject=subject,
            external_url="https://example.com/x.pdf",
        )

    def test_db_rejects_syllabus_without_program(self, chapter):
        self._assert_rejected(
            material_type=StudyMaterial.MaterialType.SYLLABUS,
            chapter=chapter,
            external_url="https://example.com/s.pdf",
        )

    def test_db_rejects_non_syllabus_program(self, program):
        self._assert_rejected(
            program=program,
            external_url="https://example.com/x.pdf",
        )

    def test_db_rejects_missing_file_and_url(self, chapter):
        self._assert_rejected(chapter=chapter)

    def test_db_accepts_valid_rows(self, program, chapter):
        StudyMaterial.objects.create(
            title="Syllabus",
            material_type=StudyMaterial.MaterialType.SYLLABUS,
            program=program,
            external_url="https://example.com/s.pdf",
        )
        StudyMaterial.objects.create(
            title="Note",
            chapter=chapter,
            external_url="https://example.com/n.pdf",
        )
