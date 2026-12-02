"""Program-scoped access gate.

Onboarding is mandatory — a student account without a StudentProfile
is *incomplete*, and program-scoped endpoints must refuse it loudly
rather than silently drawing from the whole bank. One exception, one
code — clients key on "needs_onboarding" and funnel the user to the
program picker.
"""

from rest_framework.exceptions import APIException


class OnboardingRequired(APIException):
    status_code = 400
    default_detail = {
        "detail": "Pick your field and program to continue.",
        "code": "needs_onboarding",
    }


def require_student_profile(user):
    """Return the user's StudentProfile or raise OnboardingRequired."""
    profile = getattr(user, "student_profile", None)
    if profile is None:
        raise OnboardingRequired()
    return profile
