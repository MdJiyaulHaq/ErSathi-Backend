from datetime import date, timedelta

from django.utils import timezone

from core.date_ranges import local_date_bounds


def test_local_date_bounds_cover_exactly_one_local_day():
    day = date(2026, 1, 15)

    start, end = local_date_bounds(day)

    assert timezone.localtime(start).date() == day
    assert timezone.localtime(end).date() == day + timedelta(days=1)
