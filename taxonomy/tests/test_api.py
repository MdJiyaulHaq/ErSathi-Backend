"""Tests for the domain-agnostic taxonomy app."""

import pytest
from django.urls import reverse

from taxonomy.models import Subject, Topic

pytestmark = pytest.mark.django_db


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
