"""Regression tests for the core app."""

import pytest

pytestmark = pytest.mark.django_db


class TestOnboardingGate:
    """Profile-less accounts (skipped registration before the gate
    existed) must get an explicit 400 needs_onboarding on every
    program-scoped endpoint — never silent unscoped data."""

    def test_practice_requires_profile(self, api, bare_user):
        api.force_authenticate(bare_user)
        r = api.get("/api/v1/questions/practice/")
        assert r.status_code == 400
        assert r.json()["code"] == "needs_onboarding"

    def test_exam_list_requires_profile(self, api, bare_user):
        api.force_authenticate(bare_user)
        r = api.get("/api/v1/assessments/exams/")
        assert r.status_code == 400
        assert r.json()["code"] == "needs_onboarding"

    def test_session_create_requires_profile(self, api, bare_user):
        api.force_authenticate(bare_user)
        r = api.post("/api/v1/progress/practice-sessions/", {})
        assert r.status_code == 400
        assert r.json()["code"] == "needs_onboarding"

    def test_onboarded_student_passes(self, api, user):
        api.force_authenticate(user)
        r = api.get("/api/v1/questions/practice/?count=2")
        assert r.status_code == 200

    def test_privileged_passes_without_profile(self, api, staff_user):
        """Staff preview the full bank — they carry no profile."""
        api.force_authenticate(staff_user)
        r = api.get("/api/v1/questions/practice/?count=2")
        assert r.status_code == 200
