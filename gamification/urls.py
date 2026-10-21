from django.urls import include, path
from rest_framework import viewsets
from rest_framework.response import Response
from rest_framework_nested import routers

from .views import BadgeViewSet, LeaderboardViewSet, PointViewSet, UserBadgeViewSet

router = routers.DefaultRouter()
router.register(r"badges", BadgeViewSet, basename="badge")
router.register(r"points", PointViewSet, basename="point")
router.register(r"user-badges", UserBadgeViewSet, basename="user-badge")
router.register(r"leaderboard", LeaderboardViewSet, basename="leaderboard")

urlpatterns = [
    path("", include(router.urls)),
]
