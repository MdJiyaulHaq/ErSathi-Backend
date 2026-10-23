from rest_framework import permissions

# Canonical group names — keep in sync with
# core/management/commands/setup_groups.py.
ADMIN_GROUP = "Administrators"
CONTENT_MANAGER_GROUP = "Content Managers"
CONTRIBUTOR_GROUP = "Contributor"


def user_in_groups(user, *names):
    return user.groups.filter(name__in=names).exists()


def is_privileged(user):
    """Elevated staff: superuser, Administrators, or Content Managers.

    Contributors carry is_staff=True purely so Django admin lets them
    log in — they must NOT inherit the broad read/write surfaces that
    historically keyed off is_staff.
    """
    return user.is_superuser or user_in_groups(
        user, ADMIN_GROUP, CONTENT_MANAGER_GROUP
    )


def is_contributor(user):
    return user_in_groups(user, CONTRIBUTOR_GROUP)


def _owner_matches(obj, user):
    """Return True if `user` owns `obj` via a user/created_by field."""
    for field in ["user", "created_by"]:
        if not hasattr(obj, field):
            continue
        owner = getattr(obj, field)
        if owner == user:
            return True
        # owner is a related profile object (e.g. StudentProfile) — compare its user
        if getattr(owner, "user_id", None) == user.pk:
            return True
        return False
    return False


class IsOwnerOrStaff(permissions.BasePermission):
    """
    Allow access to admin users or the owner of an object.
    """

    def has_object_permission(self, request, view, obj):
        if is_privileged(request.user):
            return True
        return _owner_matches(obj, request.user)


class IsOwnerReadOnlyOrStaff(permissions.BasePermission):
    """
    Owners may read/create but never modify results — staff have full access.
    Use for attempt/score data students must not tamper with.
    """

    def has_object_permission(self, request, view, obj):
        if is_privileged(request.user):
            return True
        if request.method in permissions.SAFE_METHODS:
            return _owner_matches(obj, request.user)
        return False


class IsAdminOrReadOnly(permissions.BasePermission):
    """
    Allow read-only access to all users and full access to admin users.
    """

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        return is_privileged(request.user)


class IsContentManagerOrReadOnly(permissions.BasePermission):
    """
    Allow read-only access to all users and full access to content staff.
    """

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        return is_privileged(request.user)


class IsContentManagerOrContributor(permissions.BasePermission):
    """Question-bank write access for Content Managers and Contributors.

    - Reads: any authenticated user.
    - Create (POST): Content Managers and Contributors — questions
      always land as drafts (status is not writable).
    - Object writes: privileged staff only, except Contributors may
      call `submit` on their own drafts to send them into review.
    """

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        if is_privileged(request.user):
            return True
        # Contributors may only create drafts; every other write is
        # staff work (reviews, publish, edit, delete).
        return request.method == "POST" and is_contributor(request.user)

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        if is_privileged(request.user):
            return True
        return (
            view.action == "submit"
            and is_contributor(request.user)
            and obj.created_by_id == request.user.id
            and obj.status == obj.Status.DRAFT
        )
