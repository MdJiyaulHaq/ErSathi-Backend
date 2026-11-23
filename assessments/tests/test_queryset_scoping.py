"""Exam catalog scoping — students see their own program's exams plus
program-less (field-wide) ones; privileged users keep the full catalog;
profile-less accounts get 400 needs_onboarding. retrieve() honors the
same queryset as list()."""

import pytest
from django.urls import reverse

from assessments.models import Exam
from taxonomy.models import Program

pytestmark = pytest.mark.django_db

LIST_URL = reverse("exam-list")


def detail_url(pk):
    return reverse("exam-detail", kwargs={"pk": pk})


def make_exam(**kw):
    defaults = {"title": "Exam", "duration": 30}
    defaults.update(kw)
    return Exam.objects.create(**defaults)


@pytest.fixture
def foreign_program(field):
    return Program.objects.create(name="MBBS", code="MBBS", field=field)


class TestListScoping:
    def test_student_sees_own_program_and_programless(
        self, api, user, program, foreign_program
    ):
        own = make_exam(title="own", program=program)
        shared = make_exam(title="shared", program=None)
        make_exam(title="foreign", program=foreign_program)

        api.force_authenticate(user)
        ids = {r["id"] for r in api.get(LIST_URL).data["results"]}
        assert ids == {str(own.id), str(shared.id)}

    def test_privileged_sees_all(self, api, staff_user, program, foreign_program):
        make_exam(title="own", program=program)
        make_exam(title="foreign", program=foreign_program)

        api.force_authenticate(staff_user)
        assert api.get(LIST_URL).data["count"] == 2

    def test_profileless_gets_needs_onboarding(self, api, bare_user):
        api.force_authenticate(bare_user)
        res = api.get(LIST_URL)
        assert res.status_code == 400
        assert res.data["code"] == "needs_onboarding"


class TestRetrieveScoping:
    def test_foreign_program_detail_404(self, api, user, foreign_program):
        foreign = make_exam(title="foreign", program=foreign_program)

        api.force_authenticate(user)
        assert api.get(detail_url(foreign.id)).status_code == 404

    def test_own_program_detail_200(self, api, user, program):
        own = make_exam(title="own", program=program)

        api.force_authenticate(user)
        assert api.get(detail_url(own.id)).status_code == 200

    def test_programless_detail_200(self, api, user):
        shared = make_exam(title="shared", program=None)

        api.force_authenticate(user)
        assert api.get(detail_url(shared.id)).status_code == 200


class TestTypeFilter:
    """?exam_type= is a real filterset field — the list page relies on
    it for server-side type filtering across pages."""

    def test_exam_type_exact(self, api, user, program):
        mock = make_exam(title="m", exam_type="MOCK", program=program)
        make_exam(title="s", exam_type="SUBJECT", program=program)

        api.force_authenticate(user)
        res = api.get(f"{LIST_URL}?exam_type=MOCK").data["results"]
        assert [r["id"] for r in res] == [str(mock.id)]

    def test_invalid_type_400(self, api, user):
        api.force_authenticate(user)
        assert api.get(f"{LIST_URL}?exam_type=NOPE").status_code == 400
