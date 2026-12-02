"""Tests for the study_materials app — permissions and scope rules."""

import pytest

from study_materials.models import StudyMaterial


@pytest.fixture
def material(chapter, user):
    return StudyMaterial.objects.create(
        title="Limits formula sheet",
        material_type=StudyMaterial.MaterialType.NOTE,
        chapter=chapter,
        external_url="https://example.com/sheet.pdf",
        created_by=user,
    )
