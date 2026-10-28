"""Throttles for the engagement app."""

from rest_framework.throttling import UserRateThrottle


class FlagDailyThrottle(UserRateThrottle):
    """Caps flag submissions — rate lives in DEFAULT_THROTTLE_RATES
    under the "flags" scope (10/day by default, DRF_FLAG_RATE env).

    Report volume is a spam vector too (a troll can report a different
    question each time, dodging the per-target unique constraints), so
    the daily cap complements the per-target dedup + 3-report gate."""

    scope = "flags"
