from django.contrib.auth import get_user_model
from django.contrib.auth import login as session_login
from django.http import (
    HttpResponseBadRequest,
    HttpResponseForbidden,
    HttpResponseRedirect,
)
from django.shortcuts import render
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.mixins import CreateModelMixin, ListModelMixin
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet, ModelViewSet, ReadOnlyModelViewSet

from core.contribution_limits import (
    contribution_cap,
    contributions_today,
    is_verified_contributor,
    review_cap,
    reviews_today,
)
from core.models import Notification, RoleApplication, StudentProfile
from core.profile_requirements import required_field_labels
from core.serializers import (
    NotificationSerializer,
    RoleApplicationSerializer,
    StudentProfileSerializer,
)

from .permissions import (
    CONTENT_MANAGER_GROUP,
    IsOwnerOrStaff,
    is_contributor,
    is_privileged,
    user_in_groups,
)


# Create your views here.
def home(request):
    return render(request, "home.html")


def admin_bridge(request):
    """JWT → session bridge into Django admin.

    The Next app authenticates with JWT; /admin/ authenticates with the
    session cookie — without this bridge contributors would hit the admin
    login form after clicking Contribute. The frontend passes the current
    access token (?token=) plus the admin path to land on (?next=).

    Guards: token must verify, user must be staff (students have no
    business in admin), and `next` is confined to /admin/ so the view
    can't be abused as an open redirect.
    """
    from rest_framework_simplejwt.exceptions import TokenError
    from rest_framework_simplejwt.tokens import AccessToken

    raw = request.GET.get("token", "")
    try:
        token = AccessToken(raw)
        user = get_user_model().objects.get(pk=token["user_id"])
    except (TokenError, KeyError, get_user_model().DoesNotExist):
        return HttpResponseForbidden("Invalid token")

    if not user.is_staff:
        return HttpResponseForbidden("Admin access required")

    next_url = request.GET.get("next") or "/admin/"
    if not next_url.startswith("/admin/"):
        return HttpResponseBadRequest("next must stay inside /admin/")

    session_login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return HttpResponseRedirect(next_url)


class StudentProfileViewSet(ModelViewSet):
    queryset = StudentProfile.objects.select_related(
        "user", "program", "program__field"
    )
    serializer_class = StudentProfileSerializer
    permission_classes = [IsAuthenticated, IsOwnerOrStaff]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["program"]
    search_fields = ["user__username", "user__email"]
    ordering_fields = ["user__date_joined", "user__first_name", "user__last_name"]
    ordering = ["user__date_joined"]

    def perform_create(self, serializer):
        # user_id is read-only in the serializer — ownership comes from the
        # request. OneToOne: a second profile for the same user is invalid.
        if StudentProfile.objects.filter(user=self.request.user).exists():
            raise ValidationError({"detail": "Profile already exists for this user."})
        serializer.save(user=self.request.user)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return StudentProfile.objects.none()
        if is_privileged(self.request.user):
            return super().get_queryset()
        return super().get_queryset().filter(user=self.request.user)

    @action(detail=False, methods=["GET", "PUT", "PATCH", "DELETE", "OPTIONS"])
    def me(self, request):
        user_id = request.user.id
        if request.method == "GET":
            try:
                student = StudentProfile.objects.get(user_id=user_id)
                # get_serializer injects request context — without it the
                # avatar field serializes as a relative /media/ path and
                # breaks off-origin (frontend on :3000).
                serializer = self.get_serializer(student)
                return Response(serializer.data)
            except StudentProfile.DoesNotExist:
                return Response({"detail": "Profile not found."}, status=404)

        elif request.method in ["PUT", "PATCH"]:
            try:
                student = StudentProfile.objects.get(user_id=user_id)
                serializer = self.get_serializer(
                    student, data=request.data, partial=True
                )
                serializer.is_valid(raise_exception=True)
                serializer.save()
                return Response(serializer.data)
            except StudentProfile.DoesNotExist:
                return Response({"detail": "Profile not found."}, status=404)

        elif request.method == "DELETE":
            # Soft delete: stamp deleted_at + deactivate. is_active=False
            # kills every open session — simplejwt's auth rule checks it
            # per request. Logging in within the grace period restores.
            try:
                student = StudentProfile.objects.get(user_id=user_id)
            except StudentProfile.DoesNotExist:
                return Response({"detail": "Profile not found."}, status=404)
            student.deleted_at = timezone.now()
            student.save(update_fields=["deleted_at"])
            user = request.user
            user.is_active = False
            user.save(update_fields=["is_active"])
            return Response(status=204)


class NotificationViewSet(ReadOnlyModelViewSet):
    """Per-user inbox — read-only except the mark-read actions.

    Notifications are produced by domain signals (badges, reviews,
    streaks) or staff announcements; users never create or edit them.
    """

    serializer_class = NotificationSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_fields = ["type", "is_read"]
    ordering_fields = ["created_at"]
    ordering = ["-created_at"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Notification.objects.none()
        # Always self-scoped — this is a personal inbox, not an admin
        # feed. Unscoping for privileged users would leak others'
        # messages AND let mark_all_read wipe everyone's unread.
        return Notification.objects.filter(user=self.request.user)

    @action(detail=True, methods=["post"])
    def mark_read(self, request, pk=None):
        from django.utils import timezone

        notification = self.get_object()
        if not notification.is_read:
            notification.is_read = True
            notification.read_at = timezone.now()
            notification.save(update_fields=["is_read", "read_at"])
        return Response(NotificationSerializer(notification).data)

    @action(detail=False, methods=["post"])
    def mark_all_read(self, request):
        from django.utils import timezone

        updated = (
            self.get_queryset()
            .filter(is_read=False)
            .update(is_read=True, read_at=timezone.now())
        )
        return Response({"marked_read": updated})

    @action(detail=False, methods=["get"])
    def unread_count(self, request):
        count = self.get_queryset().filter(is_read=False).count()
        return Response({"unread": count})


class RoleApplicationViewSet(CreateModelMixin, ListModelMixin, GenericViewSet):
    """Role requests — students/contributors apply; staff decide in admin.

    GET /role-applications/          → own application history
    POST /role-applications/         → {target_role, motivation}
    GET /role-applications/me/       → role + daily-usage summary for the
                                       settings page's contributor card
    """

    serializer_class = RoleApplicationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        # Schema generation has no real user — AnonymousUser can't
        # filter a UUID FK. Same guard the other viewsets use.
        if getattr(self, "swagger_fake_view", False):
            return RoleApplication.objects.none()
        return RoleApplication.objects.filter(user=self.request.user).select_related(
            "decided_by"
        )

    @action(detail=False, methods=["get"])
    def me(self, request):
        user = request.user
        profile = getattr(user, "student_profile", None)
        return Response(
            {
                "applications": self.get_serializer(
                    self.get_queryset(), many=True
                ).data,
                "is_contributor": is_contributor(user),
                "is_verified_contributor": is_verified_contributor(user),
                "is_content_manager": user_in_groups(user, CONTENT_MANAGER_GROUP),
                # Review rights follow is_privileged (superuser, Admins,
                # Content Managers) — a superuser isn't in the CM group
                # but can still decide. The queue keys off this, not the
                # narrower CM-group flag.
                "can_review": is_privileged(user),
                "contributions_today": contributions_today(user),
                "contribution_cap": contribution_cap(user),
                "reviews_today": reviews_today(user),
                "review_cap": review_cap(user),
                "profile": {
                    "complete": bool(profile and profile.is_complete),
                    "missing": (
                        profile.missing_required_labels()
                        if profile
                        else required_field_labels()
                    ),
                },
            }
        )
