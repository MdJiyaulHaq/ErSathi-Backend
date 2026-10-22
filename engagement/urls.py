from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import LikedItemViewSet, TagViewSet, UserNoteViewSet

tags_router = DefaultRouter()
tags_router.register("", TagViewSet, basename="tag")

likes_router = DefaultRouter()
likes_router.register("", LikedItemViewSet, basename="liked-items")

notes_router = DefaultRouter()
notes_router.register("", UserNoteViewSet, basename="user-notes")

urlpatterns = [
    path("tags/", include(tags_router.urls)),
    path("likes/", include(likes_router.urls)),
    path("notes/", include(notes_router.urls)),
]
