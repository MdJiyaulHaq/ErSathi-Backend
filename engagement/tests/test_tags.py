"""Tests for the engagement app: likes ownership, notes, tags."""

import pytest

from engagement.models import Tag, TaggedItem

pytestmark = pytest.mark.django_db


class TestTags:
    def test_tag_and_tagged_item(self, question):
        tag = Tag.objects.create(label="High Yield")
        item = TaggedItem.objects.create(tag=tag, question=question)
        assert tag.slug == "high-yield"
        assert item.question == question

    def test_duplicate_tagging_rejected(self, question):
        tag = Tag.objects.create(label="Revision")
        TaggedItem.objects.create(tag=tag, question=question)
        with pytest.raises(Exception):
            TaggedItem.objects.create(tag=tag, question=question)
