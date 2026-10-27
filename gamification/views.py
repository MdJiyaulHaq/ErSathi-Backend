from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import permissions, viewsets
from rest_framework.filters import OrderingFilter, SearchFilter

from core.permissions import IsAdminOrReadOnly, is_privileged
from gamification.models import Badge, Leaderboard, Point, Streak, UserBadge

from .serializers import (
    BadgeSerializer,
    LeaderboardSerializer,
    PointSerializer,
    StreakSerializer,
    UserBadgeSerializer,
)
from .services import current_period_keys


class BadgeViewSet(viewsets.ModelViewSet):
    queryset = Badge.objects.select_related("created_by")
    serializer_class = BadgeSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["name", "description", "active"]
    search_fields = ["name", "description"]
    ordering_fields = ["created_at"]
    ordering = ["-created_at"]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)


class UserBadgeViewSet(viewsets.ModelViewSet):
    queryset = UserBadge.objects.select_related("user", "badge")
    serializer_class = UserBadgeSerializer
    # Read-only for students (who still see only their own via get_queryset),
    # staff-only writes — students must not award themselves badges.
    permission_classes = [permissions.IsAuthenticated, IsAdminOrReadOnly]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["user", "badge", "awarded_at", "active"]
    search_fields = ["user__username", "badge__name"]
    ordering_fields = ["awarded_at"]
    ordering = ["-awarded_at"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return UserBadge.objects.none()
        if is_privileged(self.request.user):
            return super().get_queryset()
        return super().get_queryset().filter(user=self.request.user)

    def perform_create(self, serializer):
        # Staff may award to anyone; omitted user defaults to self.
        user = serializer.validated_data.get("user") or self.request.user
        serializer.save(user=user)


class PointViewSet(viewsets.ModelViewSet):
    queryset = Point.objects.select_related("user")
    serializer_class = PointSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminOrReadOnly]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["user", "value", "reason", "type", "created_at"]
    search_fields = ["user__username", "reason"]
    ordering_fields = ["created_at"]
    ordering = ["-created_at"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Point.objects.none()
        if is_privileged(self.request.user):
            return super().get_queryset()
        return super().get_queryset().filter(user=self.request.user)

    def perform_create(self, serializer):
        # Staff may award to anyone; omitted user defaults to self.
        user = serializer.validated_data.get("user") or self.request.user
        serializer.save(user=user)


class LeaderboardViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Leaderboard.objects.select_related("user", "user__student_profile")
    serializer_class = LeaderboardSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["user", "period", "period_key", "total_points", "last_updated"]
    search_fields = ["user__username"]
    ordering_fields = ["total_points", "last_updated"]
    ordering = ["-total_points"]

    def get_queryset(self):
        qs = super().get_queryset()
        params = self.request.query_params
        period = params.get("period")
        # Period-only clients mean "the current bucket". Without a
        # period_key, every historical week/month bucket leaks in as
        # duplicate rows per user once time rolls over. Scoping to
        # the current key also lets the (period, period_key,
        # -total_points) index serve the board as a pure index scan.
        if period and "period_key" not in params:
            for p, key in current_period_keys():
                if p == period:
                    return qs.filter(period_key=key)
        return qs


class StreakViewSet(viewsets.ReadOnlyModelViewSet):
    """Streaks are touched by activity — clients never write them.
    Non-staff users only ever see their own."""

    queryset = Streak.objects.select_related("user")
    serializer_class = StreakSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_fields = ["user", "current_count", "longest_count"]
    ordering_fields = ["current_count", "longest_count"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Streak.objects.none()
        qs = super().get_queryset()
        if is_privileged(self.request.user):
            return qs
        return qs.filter(user=self.request.user)
