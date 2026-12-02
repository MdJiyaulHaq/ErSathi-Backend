"""Tests for the typed question bank and single-gate review workflow."""

import pytest

pytestmark = pytest.mark.django_db


class TestQuestionAdminGates:
    """A contributor who submits a question must never see the review
    controls — approve/reject belong to Content Managers. The author
    sees pipeline status ('Pending approval' / 'Approved') instead."""

    def _make_contributor(self, author):
        """Group + is_staff (the instant grant), plus real group perms
        so the changelist resolves like production."""
        from django.contrib.auth.models import Group
        from django.core.management import call_command

        from core.permissions import CONTRIBUTOR_GROUP

        call_command("setup_groups")
        author.groups.add(Group.objects.get(name=CONTRIBUTOR_GROUP))
        author.is_staff = True
        author.save(update_fields=["is_staff"])

    def test_contributor_sees_status_not_review_controls(
        self, client, author, draft_question
    ):
        draft_question.submit_for_review()
        self._make_contributor(author)
        client.force_login(author)

        r = client.get("/admin/questions/question/")

        assert r.status_code == 200
        html = r.content.decode()
        assert "Pending approval" in html
        # No review controls — not as row chips, not as bulk actions.
        assert f"{draft_question.pk}/approve/" not in html
        assert f"{draft_question.pk}/reject/" not in html
        assert "approve_gate" not in html
        assert "reject_gate" not in html

    def test_published_row_shows_approved_to_author(
        self, client, author, published_question
    ):
        self._make_contributor(author)
        client.force_login(author)

        r = client.get("/admin/questions/question/")

        assert "Approved" in r.content.decode()

    def test_reviewer_sees_review_controls(self, client, staff_user, draft_question):
        from django.core.management import call_command

        call_command("setup_groups")  # real CM perms for the changelist
        draft_question.submit_for_review()
        client.force_login(staff_user)

        r = client.get("/admin/questions/question/")

        html = r.content.decode()
        assert f"{draft_question.pk}/approve/" in html
        assert f"{draft_question.pk}/reject/" in html
        assert "approve_gate" in html
