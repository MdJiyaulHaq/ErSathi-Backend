"""Tests for the exam engine: sections, pool draws, frozen papers,
retakes, and negative-marking grading."""

from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

pytestmark = pytest.mark.django_db


class TestStartRules:
    """Windows, attempt caps, and retakes."""

    def test_max_attempts_enforced(self, user, exam):
        exam.start_attempt(user)
        with pytest.raises(ValidationError):
            exam.start_attempt(user)

    def test_retakes_number_attempts(self, user, exam):
        exam.max_attempts = 2
        exam.save()
        first = exam.start_attempt(user)
        first.submit()
        second = exam.start_attempt(user)
        assert (first.attempt_no, second.attempt_no) == (1, 2)

    def test_cannot_start_before_window(self, user, exam):
        exam.opens_at = timezone.now() + timedelta(days=1)
        exam.save()
        with pytest.raises(ValidationError):
            exam.start_attempt(user)

    def test_cannot_start_after_window(self, user, exam):
        exam.closes_at = timezone.now() - timedelta(days=1)
        exam.save()
        with pytest.raises(ValidationError):
            exam.start_attempt(user)
