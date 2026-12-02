"""Tests for the engagement app: likes ownership, notes, tags."""

import pytest

from engagement.models import Comment, FlaggedItem

pytestmark = pytest.mark.django_db


class TestFlaggedItem:
    """Content reports: one flag per user per object (question or comment)."""

    def test_flag_question(self, user, question):
        flag = FlaggedItem.objects.create(
            user=user,
            question=question,
            reason=FlaggedItem.Reason.WRONG_ANSWER,
            detail="option B is wrong",
        )
        assert flag.status == FlaggedItem.Status.OPEN
        assert flag.question == question

    def test_flag_comment(self, user, question):
        comment = Comment.objects.create(user=user, question=question, body="x")
        flag = FlaggedItem.objects.create(
            user=user, comment=comment, reason="inappropriate"
        )
        assert flag.comment == comment

    def test_flag_requires_exactly_one_target(self, user, question):
        with pytest.raises(Exception):
            FlaggedItem.objects.create(user=user, reason="typo")

    def test_duplicate_flag_rejected(self, user, question):
        FlaggedItem.objects.create(user=user, question=question, reason="typo")
        with pytest.raises(Exception):
            FlaggedItem.objects.create(user=user, question=question, reason="other")

    def test_owner_scoping(self, api, user, staff_user, bare_user, question):
        # Three distinct reporters — the question hits the escalation
        # threshold, so staff sees every open report on it.
        FlaggedItem.objects.create(user=user, question=question, reason="typo")
        FlaggedItem.objects.create(user=staff_user, question=question, reason="other")
        FlaggedItem.objects.create(user=bare_user, question=question, reason="unclear")

        api.force_authenticate(user)
        response = api.get("/api/v1/flags/")
        assert response.status_code == 200
        assert response.data["count"] == 1

        api.force_authenticate(staff_user)
        response = api.get("/api/v1/flags/")
        assert response.data["count"] == 3

    def test_status_is_not_writable_by_flagger(self, api, user, question):
        api.force_authenticate(user)
        response = api.post(
            "/api/v1/flags/",
            {
                "question": question.pk,
                "reason": "wrong_answer",
                "status": "resolved",  # ignored — reporter can't self-resolve
            },
            format="json",
        )
        assert response.status_code == 201
        flag = FlaggedItem.objects.get(user=user)
        assert flag.status == FlaggedItem.Status.OPEN


class TestFlagEscalation:
    """A lone report never reaches staff — ESCALATION_THRESHOLD
    distinct-user reports on the same target enter triage instead."""

    def test_single_report_hidden_from_staff(self, api, user, staff_user, question):
        FlaggedItem.objects.create(user=user, question=question, reason="typo")

        api.force_authenticate(staff_user)
        response = api.get("/api/v1/flags/")
        assert response.data["count"] == 0

    def test_two_reports_still_hidden(self, api, user, bare_user, staff_user, question):
        FlaggedItem.objects.create(user=user, question=question, reason="typo")
        FlaggedItem.objects.create(user=bare_user, question=question, reason="other")

        api.force_authenticate(staff_user)
        response = api.get("/api/v1/flags/")
        assert response.data["count"] == 0

    def test_third_report_escalates_all_flags(
        self, api, user, bare_user, reviewer1, staff_user, question
    ):
        FlaggedItem.objects.create(user=user, question=question, reason="typo")
        FlaggedItem.objects.create(user=bare_user, question=question, reason="other")
        api.force_authenticate(staff_user)
        assert api.get("/api/v1/flags/").data["count"] == 0

        FlaggedItem.objects.create(user=reviewer1, question=question, reason="unclear")
        response = api.get("/api/v1/flags/")
        assert response.data["count"] == 3
        assert {row["open_flag_count"] for row in response.data["results"]} == {3}

    def test_triaged_flag_stays_visible_below_threshold(
        self, api, user, staff_user, question
    ):
        """History is never hidden — a resolved flag shows even when
        its target never reached the escalation threshold."""
        flag = FlaggedItem.objects.create(user=user, question=question, reason="typo")
        flag.status = FlaggedItem.Status.RESOLVED
        flag.resolved_by = staff_user
        flag.save()

        api.force_authenticate(staff_user)
        response = api.get("/api/v1/flags/")
        assert response.data["count"] == 1

    def test_reporter_always_sees_own_flag(self, api, user, staff_user, question):
        """Sub-threshold doesn't hide the flag from its own reporter."""
        FlaggedItem.objects.create(user=user, question=question, reason="typo")

        api.force_authenticate(user)
        response = api.get("/api/v1/flags/")
        assert response.data["count"] == 1
        assert response.data["results"][0]["open_flag_count"] == 1

    def test_daily_report_cap(self, api, user, question, monkeypatch):
        """Submissions beyond the daily cap are throttled — the check
        runs before validation, so even a would-be duplicate POST
        counts against the cap (that's the anti-spam point).

        monkeypatch.setitem mutates THROTTLE_RATES in place — DRF binds
        that dict as a class attribute at import, so swapping in a new
        dict via override_settings would never reach the throttle."""
        from engagement.throttles import FlagDailyThrottle

        monkeypatch.setitem(FlagDailyThrottle.THROTTLE_RATES, "flags", "1/day")
        api.force_authenticate(user)
        payload = {"question": question.pk, "reason": "typo"}
        assert api.post("/api/v1/flags/", payload, format="json").status_code == 201
        assert api.post("/api/v1/flags/", payload, format="json").status_code == 429
