from datetime import timedelta

from django.db.models import Count
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import permissions, viewsets
from rest_framework.decorators import action
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.response import Response

from core.date_ranges import local_date_bounds
from core.permissions import IsAdminOrReadOnly, is_privileged
from gamification.models import Badge, Leaderboard, Point, Streak, UserBadge

from .serializers import (
    ActivitySerializer,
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

    @action(detail=False, methods=["get"])
    def rank(self, request):
        """GET /gamification/leaderboard/rank/?period=weekly&user={id}

        Returns the user's rank and points for a given period without
        fetching the entire leaderboard. Uses a count query to calculate
        rank efficiently.
        """
        period = request.query_params.get("period", "weekly")
        user_id = request.query_params.get("user")

        if not user_id:
            return Response(
                {"error": "user parameter is required"},
                status=400,
            )

        # Get current period_key for the requested period
        period_key = None
        for p, key in current_period_keys():
            if p == period:
                period_key = key
                break

        if not period_key:
            return Response(
                {"error": f"Invalid period: {period}"},
                status=400,
            )

        # Get user's leaderboard entry
        user_entry = Leaderboard.objects.filter(
            user_id=user_id,
            period=period,
            period_key=period_key,
        ).first()

        if not user_entry:
            return Response(
                {
                    "rank": None,
                    "total_points": 0,
                    "period": period,
                    "period_key": period_key,
                }
            )

        # Calculate rank: count users with more points + 1
        # This is efficient with the (period, period_key, -total_points) index
        rank = (
            Leaderboard.objects.filter(
                period=period,
                period_key=period_key,
                total_points__gt=user_entry.total_points,
            ).count()
            + 1
        )

        return Response(
            {
                "rank": rank,
                "total_points": user_entry.total_points,
                "period": period,
                "period_key": period_key,
                "user": user_entry.user_id,
            }
        )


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


class ActivityViewSet(viewsets.ViewSet):
    """Daily activity heatmap data — read-only, scoped to the authenticated user.

    Aggregates Point rows by date, excluding BONUS and SYSTEM types.
    The level is computed from count: 0, 1, 2-4, 5+.
    """

    permission_classes = [permissions.IsAuthenticated]

    def _compute_level(self, count: int) -> int:
        """Map activity count to heatmap level (0-3)."""
        if count == 0:
            return 0
        if count == 1:
            return 1
        if count <= 4:
            return 2
        return 3

    @action(detail=False, methods=["get"])
    def heatmap(self, request):
        """GET /gamification/activity/heatmap/?days=365

        Returns daily activity counts for the contribution grid.
        Cached for 1 hour per user/days combination.
        """
        from django.core.cache import cache

        days = int(request.query_params.get("days", 365))
        days = min(max(days, 1), 365)  # Clamp to 1-365

        # Cache key includes user and days to avoid cross-user contamination
        cache_key = f"activity_heatmap:{request.user.id}:{days}"
        cached_data = cache.get(cache_key)

        if cached_data is not None:
            return Response(cached_data)

        since = timezone.localdate() - timedelta(days=days - 1)
        start, _end = local_date_bounds(since)

        # Aggregate Point rows by date, excluding BONUS and SYSTEM
        qs = (
            Point.objects.filter(
                user=request.user,
                type__in=[
                    Point.PointType.PRACTICE,
                    Point.PointType.EXAM,
                    Point.PointType.CONTRIBUTION,
                ],
                created_at__gte=start,
            )
            .values("created_at__date")
            .annotate(count=Count("id"))
            .order_by("created_at__date")
        )

        # Build a date-indexed map
        activity_by_date = {row["created_at__date"]: row["count"] for row in qs}

        # Fill missing dates with zeros
        result = []
        current = since
        while current <= timezone.localdate():
            count = activity_by_date.get(current, 0)
            level = self._compute_level(count)
            result.append(
                {
                    "date": current.isoformat(),
                    "count": count,
                    "level": level,
                }
            )
            current += timedelta(days=1)

        serializer = ActivitySerializer(result, many=True)
        response_data = serializer.data

        # Cache for 1 hour (3600 seconds)
        cache.set(cache_key, response_data, 3600)

        return Response(response_data)
