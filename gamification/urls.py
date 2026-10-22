from django.urls import include, path
from rest_framework_nested import routers

from .views import (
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

urlpatterns = [
    path("", include(router.urls)),
]
