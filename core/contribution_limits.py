"""Daily rate limits by role tier.

- Contributors (group member, application still pending)  → 10 contributions/day
- Verified contributors (application approved)            → 20 contributions/day
- Content managers                                        → 30 reviews/day
- Administrators / superusers                             → unlimited

"Contribution" = a created Question (draft). "Verification" = a
QuestionReview decision recorded by the reviewer.

A user promoted to the Contributor group directly (no application, e.g. a
manual group add) falls back to the *unverified* cap — the safe default.
"""

from django.core.exceptions import ValidationError
from django.utils import timezone

from core.date_ranges import local_date_bounds
from core.models import RoleApplication
from core.permissions import (
    ADMIN_GROUP,
    CONTENT_MANAGER_GROUP,
    is_contributor,
    is_privileged,
    user_in_groups,
)

CONTRIBUTION_LIMIT_UNVERIFIED = 10
CONTRIBUTION_LIMIT_VERIFIED = 20
REVIEW_LIMIT_CONTENT_MANAGER = 30


def is_verified_contributor(user):
    """Contributor whose *latest* application is approved — the higher tier.

    Verification tracks the newest contributor application, not any
    historical approval: a demoted contributor who re-applies returns
    to the unverified cap until staff decide the fresh request. An
    ``exists(approved)`` check would let that pending applicant keep
    the 20/day tier off a stale approval — while the UI simultaneously
    reports the application as pending.

    Membership is required too: verified is a tier *of* contributor,
    not a standalone state. An admin removing the user's groups
    demotes them even though the approved application stays on
    record — without the group check the status API reports
    verified-but-not-contributor and the UI renders contradictory
    states at once.
    """
    if not is_contributor(user):
        return False
    latest = (
        user.role_applications.filter(
            target_role=RoleApplication.TargetRole.CONTRIBUTOR
        )
        .values_list("status", flat=True)
        .first()  # Meta ordering -created_at → newest application
    )
    return latest == RoleApplication.Status.APPROVED


def _today():
    return timezone.localdate()


def contributions_today(user):
    from questions.models import Question

    start, end = local_date_bounds(_today())
    return Question.objects.filter(
        created_by=user, created_at__gte=start, created_at__lt=end
    ).count()


def reviews_today(user):
    from questions.models import QuestionReview

    start, end = local_date_bounds(_today())
    return QuestionReview.objects.filter(
        reviewer=user, created_at__gte=start, created_at__lt=end
    ).count()


def contribution_cap(user):
    """Max contributions/day, or None for unlimited (privileged staff).

    Returns 0 for users who cannot contribute at all (plain students).
    """
    if is_privileged(user):
        return None
    if not is_contributor(user):
        return 0
    return (
        CONTRIBUTION_LIMIT_VERIFIED
        if is_verified_contributor(user)
        else CONTRIBUTION_LIMIT_UNVERIFIED
    )


def review_cap(user):
    """Max review decisions/day, or None for unlimited."""
    if user.is_superuser or user_in_groups(user, ADMIN_GROUP):
        return None
    if user_in_groups(user, CONTENT_MANAGER_GROUP):
        return REVIEW_LIMIT_CONTENT_MANAGER
    return None


def enforce_contribution_cap(user):
    cap = contribution_cap(user)
    if cap is not None and contributions_today(user) >= cap:
        raise ValidationError(
            {
                "detail": (
                    f"Daily contribution limit reached ({cap}). "
                    "Try again tomorrow"
                    + (
                        " — or get verified by staff for a higher limit."
                        if cap == CONTRIBUTION_LIMIT_UNVERIFIED
                        else "."
                    )
                )
            }
        )


def enforce_review_cap(user):
    cap = review_cap(user)
    if cap is not None and reviews_today(user) >= cap:
        raise ValidationError({"detail": f"Daily verification limit reached ({cap})."})
