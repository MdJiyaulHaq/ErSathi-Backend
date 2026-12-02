from datetime import date, datetime, time, timedelta

from django.utils import timezone


def local_date_bounds(day: date) -> tuple[datetime, datetime]:
    local_timezone = timezone.get_current_timezone()
    start = timezone.make_aware(datetime.combine(day, time.min), local_timezone)
    end = timezone.make_aware(
        datetime.combine(day + timedelta(days=1), time.min), local_timezone
    )
    return start, end
