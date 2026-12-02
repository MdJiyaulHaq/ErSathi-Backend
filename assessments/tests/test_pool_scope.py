"""An unscoped pool must never fall back to the whole question bank.

clean() guards the admin form only — draw_questions() is what the exam
engine calls, so the guard must live on the draw path itself.
"""

import pytest
from django.core.exceptions import ValidationError

from assessments.models import Exam, ExamSection, SectionPool

pytestmark = pytest.mark.django_db


class TestPoolScope:
    @pytest.fixture
    def pool_exam(self, staff_user):
        """An exam whose only section draws from an unscoped pool."""
        exam = Exam.objects.create(
            title="Unscoped pool exam", duration=30, created_by=staff_user
        )
        section = ExamSection.objects.create(
            exam=exam, title="Pool", position=1, kind=ExamSection.Kind.POOL
        )
        SectionPool.objects.create(section=section, draw_count=1)
        return exam

    def test_draw_questions_requires_scope(self, pool_exam):
        pool = pool_exam.sections.first().pools.first()
        with pytest.raises(ValidationError):
            pool.draw_questions()

    def test_start_attempt_rejects_unscoped_pool(self, pool_exam, user):
        """start_attempt is atomic — the attempt and paper roll back
        instead of silently drawing from the entire bank."""
        with pytest.raises(ValidationError):
            pool_exam.start_attempt(user)
        assert not pool_exam.attempts.exists()

    def test_published_count_skips_unscoped_pool(self, pool_exam, published_questions):
        """Skip the invalid pool — never count the whole bank as
        reachable, even with published questions in the fixture."""
        assert pool_exam.published_questions_count() == 0
