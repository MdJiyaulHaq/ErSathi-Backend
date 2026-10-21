from django.shortcuts import render
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import permissions, viewsets
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from core.permissions import IsOwnerOrStaff, IsOwnerReadOnlyOrStaff
from progress.models import ChapterProgress, QuestionAttempt

from .serializers import ChapterProgressSerializer, QuestionAttemptSerializer


# Create your views here.
class QuestionAttemptViewSet(viewsets.ModelViewSet):
    queryset = QuestionAttempt.objects.select_related(
        "student", "question", "selected_answer"
    )
    serializer_class = QuestionAttemptSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerReadOnlyOrStaff]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["question", "is_correct", "answered_at"]
    search_fields = ["student__username", "question__text"]
    ordering_fields = ["answered_at", "time_taken"]
    ordering = ["-answered_at"]
    pagination_class = PageNumberPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return QuestionAttempt.objects.none()
        if self.request.user.is_staff:
            return super().get_queryset()
        return super().get_queryset().filter(student=self.request.user)

    def perform_create(self, serializer):
        serializer.save(student=self.request.user)


class ChapterProgressViewSet(viewsets.ModelViewSet):
    queryset = ChapterProgress.objects.select_related("student", "chapter")
    serializer_class = ChapterProgressSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["chapter", "completion_percentage", "completion_date"]
    search_fields = ["chapter__title", "student__username"]
    ordering_fields = ["start_date", "completion_date", "last_accessed"]
    ordering = ["-last_accessed"]
    pagination_class = PageNumberPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ChapterProgress.objects.none()
        if self.request.user.is_staff:
            return super().get_queryset()
        return super().get_queryset().filter(student=self.request.user)

    def perform_create(self, serializer):
        serializer.save(student=self.request.user)
