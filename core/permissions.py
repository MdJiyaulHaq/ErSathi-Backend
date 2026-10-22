from rest_framework import permissions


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
        if request.user.is_staff:
            return True
        return _owner_matches(obj, request.user)


class IsOwnerReadOnlyOrStaff(permissions.BasePermission):
    """
    Owners may read/create but never modify results — staff have full access.
    Use for attempt/score data students must not tamper with.
    """

    def has_object_permission(self, request, view, obj):
        if request.user.is_staff:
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
        return request.user.is_staff


class IsAcademicStaffOrReadOnly(permissions.BasePermission):
    """
    Allow read-only access to all users and full access to academic staff members.
    """

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        return (
            request.user.groups.filter(name="Academic Staff").exists()
            or request.user.is_staff
        )


class IsAcademicStaffOrContributor(permissions.BasePermission):
    """Question-bank write access for staff and Contributors.

    - Reads: any authenticated user.
    - Create (POST): Academic Staff, Contributors, or staff flag —
      questions always land as drafts (status is not writable).
    - Object writes: staff only, except Contributors may call `submit`
      on their own drafts to send them through the two-gate review.
    """

    def _is_academic(self, user):
        return (
            user.is_staff
            or user.groups.filter(name="Academic Staff").exists()
        )

    def _is_contributor(self, user):
        return user.groups.filter(name="Contributor").exists()

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        if self._is_academic(request.user):
            return True
        # Contributors may only create drafts; every other write is
        # staff work (reviews, publish, edit, delete).
        return request.method == "POST" and self._is_contributor(
            request.user
        )

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        if self._is_academic(request.user):
            return True
        return (
            view.action == "submit"
            and self._is_contributor(request.user)
            and obj.created_by_id == request.user.id
            and obj.status == obj.Status.DRAFT
        )
