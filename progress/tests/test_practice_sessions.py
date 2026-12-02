"""PracticeSession lifecycle — the zombie sweep.

Open sittings can't be resumed (the drawn questions live only in
client memory), so any row left in_progress is dead — tab closed,
navigated away, page refreshed. The API sweeps them to 'abandoned'
on list and on create, keeping history honest: done or left.
"""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from core.models import User
from progress.models import PracticeSession, QuestionAttempt
from progress.serializers import PracticeSessionSerializer

pytestmark = pytest.mark.django_db

SESSIONS_URL = "/api/v1/progress/practice-sessions/"


def make_open_session(user, **kw):
    return PracticeSession.objects.create(user=user, question_count=10, **kw)


class TestSessionSweep:
    def test_list_sweeps_open_sessions(self, api, user):
        zombie = make_open_session(user)

        api.force_authenticate(user)
        r = api.get(SESSIONS_URL)

        assert r.status_code == 200
        zombie.refresh_from_db()
        assert zombie.status == PracticeSession.Status.ABANDONED
        assert zombie.completed_at is not None
        assert r.data["results"][0]["status"] == "abandoned"

    def test_create_supersedes_open_session(self, api, user):
        zombie = make_open_session(user)

        api.force_authenticate(user)
        r = api.post(SESSIONS_URL, {"question_count": 5})

        assert r.status_code == 201
        zombie.refresh_from_db()
        assert zombie.status == PracticeSession.Status.ABANDONED
        # The new sitting itself is live — the sweep ran before save.
        assert r.data["status"] == "in_progress"

    def test_sweep_leaves_finished_and_other_users_alone(self, api, user):
        done = make_open_session(user)
        done.finish()
        other = User.objects.create_user(username="other1", email="o@e.com")
        others_open = make_open_session(other)

        api.force_authenticate(user)
        api.get(SESSIONS_URL)

        done.refresh_from_db()
        others_open.refresh_from_db()
        assert done.status == PracticeSession.Status.COMPLETED
        assert others_open.status == PracticeSession.Status.IN_PROGRESS

    def test_sweep_is_idempotent(self, api, user):
        api.force_authenticate(user)
        assert api.get(SESSIONS_URL).status_code == 200
        assert api.get(SESSIONS_URL).status_code == 200
        assert PracticeSession.abandon_open(user) == 0


def test_session_scorecards_use_prefetched_attempts(user, question_with_options):
    question, _ = question_with_options
    session_ids = []
    expected_correct = 0
    for index in range(5):
        session = PracticeSession.objects.create(user=user, question_count=1)
        session_ids.append(session.pk)
        is_correct = index % 2 == 0
        expected_correct += is_correct
        QuestionAttempt.objects.create(
            user=user,
            session=session,
            question=question,
            is_correct=is_correct,
        )

    sessions = list(
        PracticeSession.objects.filter(pk__in=session_ids).prefetch_related("attempts")
    )
    with CaptureQueriesContext(connection) as queries:
        data = PracticeSessionSerializer(sessions, many=True).data

    assert len(queries.captured_queries) == 0
    assert all(row["answered_count"] == 1 for row in data)
    assert sum(row["correct_count"] for row in data) == expected_correct
