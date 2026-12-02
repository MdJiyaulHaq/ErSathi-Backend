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
    return user.is_superuser or user_in_groups(user, ADMIN_GROUP, CONTENT_MANAGER_GROUP)


def is_admin(user):
    """Administrators only — for decisions that grant or strip roles
    (role applications, group management). CMs must not reach these."""
    return user.is_superuser or user_in_groups(user, ADMIN_GROUP)


def is_contributor(user):
    return user_in_groups(user, CONTRIBUTOR_GROUP)


def _nav_perm(perm):
    """Factory for Unfold sidebar item permissions.

    `SIDEBAR.navigation` items take a `"permission"` dotted path to a
    `callable(request) -> bool`; import_string resolves module attrs,
    so each checker below is a module-level callable created here.
    """
    return lambda request: request.user.has_perm(perm)


_NAV_PERMS = {
    "nav_view_questions": "questions.view_question",
    "nav_view_questionstems": "questions.view_questionstem",
    "nav_view_questionreviews": "questions.view_questionreview",
    "nav_view_studymaterials": "study_materials.view_studymaterial",
    "nav_view_fields": "taxonomy.view_field",
    "nav_view_programs": "taxonomy.view_program",
    "nav_view_subjects": "taxonomy.view_subject",
    "nav_view_chapters": "taxonomy.view_chapter",
    "nav_view_topics": "taxonomy.view_topic",
    "nav_view_exams": "assessments.view_exam",
    "nav_view_examsections": "assessments.view_examsection",
    "nav_view_examattempts": "assessments.view_examattempt",
    "nav_view_chapterprogress": "progress.view_chapterprogress",
    "nav_view_questionattempts": "progress.view_questionattempt",
    "nav_view_skillmastery": "progress.view_skillmastery",
    "nav_view_reviewcards": "progress.view_reviewcard",
    "nav_view_reviewlogs": "progress.view_reviewlog",
    "nav_view_studygoals": "progress.view_studygoal",
    "nav_view_badges": "gamification.view_badge",
    "nav_view_userbadges": "gamification.view_userbadge",
    "nav_view_points": "gamification.view_point",
    "nav_view_leaderboards": "gamification.view_leaderboard",
    "nav_view_streaks": "gamification.view_streak",
    "nav_view_tags": "engagement.view_tag",
    "nav_view_taggeditems": "engagement.view_taggeditem",
    "nav_view_likeditems": "engagement.view_likeditem",
    "nav_view_flaggeditems": "engagement.view_flaggeditem",
    "nav_view_bookmarkeditems": "engagement.view_bookmarkeditem",
    "nav_view_comments": "engagement.view_comment",
    "nav_view_usernotes": "engagement.view_usernote",
    "nav_view_users": "core.view_user",
    "nav_view_studentprofiles": "core.view_studentprofile",
    "nav_view_notifications": "core.view_notification",
    "nav_view_roleapplications": "core.view_roleapplication",
    "nav_view_groups": "auth.view_group",
}

for _name, _perm in _NAV_PERMS.items():
    globals()[_name] = _nav_perm(_perm)
del _name, _perm, _nav_perm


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
