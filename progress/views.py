from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import permissions, viewsets
from rest_framework.decorators import action
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.pagination import PageNumberPagination

from rest_framework.response import Response

from core.permissions import IsOwnerOrStaff, IsOwnerReadOnlyOrStaff
from progress.models import ChapterProgress, QuestionAttempt, ReviewCard, SkillMastery
from progress.services import due_review_cards

from .serializers import (
    ChapterProgressSerializer,
    QuestionAttemptSerializer,
    ReviewCardSerializer,
    SkillMasterySerializer,
)


class QuestionAttemptViewSet(viewsets.ModelViewSet):
    queryset = QuestionAttempt.objects.select_related(
        "user", "question", "selected_answer"
    )
    serializer_class = QuestionAttemptSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerReadOnlyOrStaff]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["question", "is_correct", "source", "answered_at"]
    search_fields = ["user__username", "question__text"]
    ordering_fields = ["answered_at", "time_taken"]
    ordering = ["-answered_at"]
    pagination_class = PageNumberPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return QuestionAttempt.objects.none()
        if self.request.user.is_staff:
            return super().get_queryset()
        return super().get_queryset().filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class ChapterProgressViewSet(viewsets.ModelViewSet):
    queryset = ChapterProgress.objects.select_related("user", "chapter")
    serializer_class = ChapterProgressSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["chapter", "completion_percentage", "completion_date"]
    search_fields = ["chapter__title", "user__username"]
    ordering_fields = ["start_date", "completion_date", "last_accessed"]
    ordering = ["-last_accessed"]
    pagination_class = PageNumberPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ChapterProgress.objects.none()
        if self.request.user.is_staff:
            return super().get_queryset()
        return super().get_queryset().filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class SkillMasteryViewSet(viewsets.ReadOnlyModelViewSet):
    """Mastery is derived from attempts — clients never write it."""

    queryset = SkillMastery.objects.select_related("user", "topic", "topic__chapter")
    serializer_class = SkillMasterySerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_fields = ["topic", "level"]
    ordering_fields = ["mastery_points", "last_reviewed_at"]
    ordering = ["-mastery_points"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return SkillMastery.objects.none()
        if self.request.user.is_staff:
            return super().get_queryset()
        return super().get_queryset().filter(user=self.request.user)


class ReviewCardViewSet(viewsets.ReadOnlyModelViewSet):
    """Spaced-repetition queue — cards are created and scheduled by the
    practice service, surfaced here for the review session."""

    queryset = ReviewCard.objects.select_related("question", "question__topic")
    serializer_class = ReviewCardSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_fields = ["question"]
    ordering_fields = ["due_at", "reps"]
    ordering = ["due_at"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ReviewCard.objects.none()
        if self.request.user.is_staff:
            return super().get_queryset()
        return super().get_queryset().filter(user=self.request.user)

    @action(detail=False, methods=["get"])
    def due(self, request):
        """Cards due right now — the spaced-repetition study queue."""
        cards = due_review_cards(request.user)
        serializer = self.get_serializer(cards, many=True)
        return Response(serializer.data)
