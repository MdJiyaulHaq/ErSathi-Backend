import django_filters
from django.db import IntegrityError
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import permissions, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.pagination import PageNumberPagination

from core.permissions import IsAdminOrReadOnly, IsOwnerOrStaff

from .models import BookmarkedItem, Comment, FlaggedItem, LikedItem, Tag, UserNote
from .serializers import (
    BookmarkedItemSerializer,
    CommentSerializer,
    FlaggedItemSerializer,
    LikedItemSerializer,
    TagSerializer,
    UserNoteSerializer,
)


class BookmarkedItemFilter(django_filters.FilterSet):
    """?model=question&object_id=123 — bookmark-state lookup without
    clients needing ContentType ids."""

    model = django_filters.CharFilter(field_name="content_type__model")

    class Meta:
        model = BookmarkedItem
        fields = ["model", "object_id", "content_type"]


class TagViewSet(viewsets.ModelViewSet):
    queryset = Tag.objects.all()
    serializer_class = TagSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminOrReadOnly]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["label", "slug"]
    search_fields = ["label", "slug"]
    ordering_fields = ["created_at", "slug"]
    pagination_class = PageNumberPagination


class LikedItemViewSet(viewsets.ModelViewSet):
    """Likes are user-owned: everyone manages their own, staff sees all."""

    queryset = LikedItem.objects.select_related("user", "content_type")
    serializer_class = LikedItemSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["content_type", "object_id"]
    search_fields = ["user__username"]
    ordering_fields = ["created_at"]
    ordering = ["-created_at"]
    pagination_class = PageNumberPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return LikedItem.objects.none()
        # Personal queue — staff get their own likes too; browsing
        # other users' data belongs in the admin, not this API.
        return super().get_queryset().filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class FlaggedItemViewSet(viewsets.ModelViewSet):
    """Content reports — users create/see their own; staff triage all.

    Reporters can't edit status (staff-only via serializer), and can't
    delete a flag once triaged (staff only).
    """

    queryset = FlaggedItem.objects.select_related("user", "content_type")
    serializer_class = FlaggedItemSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_fields = ["content_type", "object_id", "reason", "status"]
    ordering_fields = ["created_at"]
    ordering = ["-created_at"]
    pagination_class = PageNumberPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return FlaggedItem.objects.none()
        qs = super().get_queryset()
        if self.request.user.is_staff:
            return qs
        return qs.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    def perform_update(self, serializer):
        # Staff resolving a flag stamps who/when automatically.
        from django.utils import timezone

        status = serializer.validated_data.get("status")
        if status in (
            FlaggedItem.Status.RESOLVED,
            FlaggedItem.Status.DISMISSED,
            FlaggedItem.Status.REVIEWED,
        ):
            serializer.save(
                resolved_by=self.request.user, resolved_at=timezone.now()
            )
        else:
            serializer.save()


class BookmarkedItemViewSet(viewsets.ModelViewSet):
    """Personal bookmarks — users manage their own saved-for-later queue."""

    queryset = BookmarkedItem.objects.select_related("user", "content_type")
    serializer_class = BookmarkedItemSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_class = BookmarkedItemFilter
    ordering_fields = ["created_at"]
    ordering = ["-created_at"]
    pagination_class = PageNumberPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return BookmarkedItem.objects.none()
        # Personal queue — see LikedItemViewSet.get_queryset.
        return super().get_queryset().filter(user=self.request.user)

    def perform_create(self, serializer):
        # content_type resolves in validate() — after run_validators —
        # so the model's unique_together is the backstop; surface the
        # IntegrityError as a clean 400 rather than a 500.
        try:
            serializer.save(user=self.request.user)
        except IntegrityError:
            raise ValidationError({"detail": "Already bookmarked."})


class CommentViewSet(viewsets.ModelViewSet):
    """Discussion threads on any object — everyone reads, authors edit
    their own, deletes are soft (is_deleted) to preserve thread context."""

    serializer_class = CommentSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_fields = ["content_type", "object_id", "parent"]
    ordering_fields = ["created_at"]
    ordering = ["created_at"]
    pagination_class = PageNumberPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Comment.objects.none()
        # Comments are public discussion — no owner scoping on read.
        # reply_count is annotated for the serializer.
        from django.db.models import Count

        return Comment.objects.select_related("user", "content_type").annotate(
            reply_count=Count("replies", distinct=True)
        )

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    def perform_destroy(self, instance):
        # Soft-delete keeps replies readable ("[deleted]" placeholder).
        instance.is_deleted = True
        instance.body = ""
        instance.save(update_fields=["is_deleted", "body", "updated_at"])


class UserNoteViewSet(viewsets.ModelViewSet):
    """Personal notes — owners manage their own, staff can audit."""

    queryset = UserNote.objects.select_related("user", "question", "topic")
    serializer_class = UserNoteSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["question", "topic"]
    search_fields = ["body", "question__text", "topic__name"]
    ordering_fields = ["created_at", "updated_at"]
    ordering = ["-updated_at"]
    pagination_class = PageNumberPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return UserNote.objects.none()
        # Personal queue — see LikedItemViewSet.get_queryset.
        return super().get_queryset().filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)
