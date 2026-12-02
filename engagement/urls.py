from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    BookmarkedItemViewSet,
    CommentViewSet,
    FlaggedItemViewSet,
    LikedItemViewSet,
    TagViewSet,
    UserNoteViewSet,
)

tags_router = DefaultRouter()
tags_router.register("", TagViewSet, basename="tag")

likes_router = DefaultRouter()
likes_router.register("", LikedItemViewSet, basename="liked-items")

notes_router = DefaultRouter()
notes_router.register("", UserNoteViewSet, basename="user-notes")

flags_router = DefaultRouter()
flags_router.register("", FlaggedItemViewSet, basename="flagged-items")

bookmarks_router = DefaultRouter()
bookmarks_router.register("", BookmarkedItemViewSet, basename="bookmarked-items")

comments_router = DefaultRouter()
comments_router.register("", CommentViewSet, basename="comments")

urlpatterns = [
    path("tags/", include(tags_router.urls)),
    path("likes/", include(likes_router.urls)),
    path("notes/", include(notes_router.urls)),
    path("flags/", include(flags_router.urls)),
    path("bookmarks/", include(bookmarks_router.urls)),
    path("comments/", include(comments_router.urls)),
]
