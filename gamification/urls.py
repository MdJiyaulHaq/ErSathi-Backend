from django.urls import include, path
from rest_framework_nested import routers

from .views import (
    ActivityViewSet,
    BadgeViewSet,
    LeaderboardViewSet,
    PointViewSet,
    StreakViewSet,
    UserBadgeViewSet,
)

router = routers.DefaultRouter()
router.register(r"badges", BadgeViewSet, basename="badge")
router.register(r"points", PointViewSet, basename="point")
router.register(r"user-badges", UserBadgeViewSet, basename="user-badge")
router.register(r"leaderboard", LeaderboardViewSet, basename="leaderboard")
router.register(r"streaks", StreakViewSet, basename="streak")

# ActivityViewSet is a plain ViewSet with a custom action — register it directly
activity_viewset = ActivityViewSet.as_view({"get": "heatmap"})

urlpatterns = [
    path("", include(router.urls)),
    path("activity/heatmap/", activity_viewset, name="activity-heatmap"),
]
