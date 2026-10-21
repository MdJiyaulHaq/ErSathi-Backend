from django.conf import settings
from django.urls import include, path
from rest_framework_nested import routers

from likes.views import LikedItemViewSet

routers = routers.DefaultRouter()
routers.register("liked-items", LikedItemViewSet, basename="liked-items")

urlpatterns = [
    path("", include(routers.urls)),
]
