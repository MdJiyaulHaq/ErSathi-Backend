from rest_framework import permissions


class IsOwnerOrReadOnly(permissions.BasePermission):
    """
    Object-level permission to only allow owners of an object to edit it.
    """

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True

        # Try to match the object's user field with the request.user
        for field in ["user", "student", "created_by"]:
            if hasattr(obj, field):
                return getattr(obj, field) == request.user
        return False


def _owner_matches(obj, user):
    """Return True if `user` owns `obj` via user/student/created_by fields.

    `student` may point at a User (progress, attempts) or a StudentProfile
    (likes) — unwrap profile-linked owners to the underlying User.
    """
    for field in ["user", "student", "created_by"]:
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
