import django_filters
from django.db import IntegrityError, models
from django.db.models import Count, OuterRef, Subquery
from django.db.models.functions import Coalesce
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import permissions, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.filters import OrderingFilter, SearchFilter

from core.pagination import StandardPagination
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
from .throttles import FlagDailyThrottle


class BookmarkedItemFilter(django_filters.FilterSet):
    """?question=123 or ?study_material=456 — bookmark-state lookup
    straight on the concrete target FKs."""

    class Meta:
        model = BookmarkedItem
        fields = ["question", "study_material"]


class TagViewSet(viewsets.ModelViewSet):
    queryset = Tag.objects.all()
    serializer_class = TagSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminOrReadOnly]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["label", "slug"]
    search_fields = ["label", "slug"]
    ordering_fields = ["created_at", "slug"]
    pagination_class = StandardPagination


class LikedItemViewSet(viewsets.ModelViewSet):
    """Likes are user-owned: everyone manages their own, staff sees all."""

    queryset = LikedItem.objects.select_related("user", "question", "comment")
    serializer_class = LikedItemSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["question", "comment"]
    search_fields = ["user__username"]
    ordering_fields = ["created_at"]
    ordering = ["-created_at"]
    pagination_class = StandardPagination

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

    queryset = FlaggedItem.objects.select_related(
        "user", "question", "comment", "resolved_by"
    )
    serializer_class = FlaggedItemSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_fields = ["question", "comment", "reason", "status", "user"]
    ordering_fields = ["created_at"]
    ordering = ["-created_at"]
    pagination_class = StandardPagination

    def get_throttles(self):
        # Submissions are rate-capped per user/day — reporting is the
        # write path that spammers hit; reading flags is harmless.
        throttles = super().get_throttles()
        if self.action == "create":
            throttles.append(FlagDailyThrottle())
        return throttles

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return FlaggedItem.objects.none()
        qs = super().get_queryset()

        # Reports on the same target, for display — lets both staff and
        # the reporter see how close a flag is to the triage threshold.
        open_flags = FlaggedItem.objects.filter(status=FlaggedItem.Status.OPEN)
        qs = qs.annotate(
            _open_flag_count=Coalesce(
                Subquery(
                    open_flags.filter(question=OuterRef("question"))
                    .values("question")
                    .annotate(n=Count("pk"))
                    .values("n")[:1]
                ),
                Subquery(
                    open_flags.filter(comment=OuterRef("comment"))
                    .values("comment")
                    .annotate(n=Count("pk"))
                    .values("n")[:1]
                ),
            )
        )

        if self.request.user.is_staff:
            # A flag only enters the triage queue once enough distinct
            # users report the same target — lone reports stay pending.
            # Triaged rows stay visible for history.
            return qs.filter(
                ~models.Q(status=FlaggedItem.Status.OPEN)
                | FlaggedItem.escalated_open_q()
            )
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
            serializer.save(resolved_by=self.request.user, resolved_at=timezone.now())
        else:
            serializer.save()


class BookmarkedItemViewSet(viewsets.ModelViewSet):
    """Personal bookmarks — users manage their own saved-for-later queue."""

    queryset = BookmarkedItem.objects.select_related(
        "user",
        "question",
        "question__chapter",
        "question__chapter__subject",
        "study_material",
    )
    serializer_class = BookmarkedItemSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_class = BookmarkedItemFilter
    ordering_fields = ["created_at"]
    ordering = ["-created_at"]
    pagination_class = StandardPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return BookmarkedItem.objects.none()
        # Personal queue — see LikedItemViewSet.get_queryset.
        return super().get_queryset().filter(user=self.request.user)

    def perform_create(self, serializer):
        # The conditional unique constraints are the backstop for
        # duplicates; surface the IntegrityError as a clean 400, not a 500.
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
    filterset_fields = ["question", "study_material", "parent"]
    ordering_fields = ["created_at"]
    ordering = ["created_at"]
    pagination_class = StandardPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Comment.objects.none()
        # Comments are public discussion — no owner scoping on read.
        # reply_count is annotated for the serializer.
        from django.db.models import Count

        return Comment.objects.select_related(
            "user", "question", "study_material", "parent"
        ).annotate(reply_count=Count("replies", distinct=True))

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
    pagination_class = StandardPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return UserNote.objects.none()
        # Personal queue — see LikedItemViewSet.get_queryset.
        return super().get_queryset().filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)
