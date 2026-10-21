from django.shortcuts import render
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import permissions, viewsets
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.pagination import PageNumberPagination

from core.permissions import IsAcademicStaffOrReadOnly

from .models import Chapter, Subject
from .serializers import ChapterSerializer, SubjectSerializer


# Create your views here.
class SubjectViewSet(viewsets.ModelViewSet):
    queryset = Subject.objects.prefetch_related("disciplines", "prerequisites")
    serializer_class = SubjectSerializer
    permission_classes = [permissions.IsAuthenticated, IsAcademicStaffOrReadOnly]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["name", "code", "disciplines", "is_core"]
    search_fields = ["name", "description", "code"]
    ordering_fields = ["name", "code", "created_at"]
    ordering = ["code"]
    pagination_class = PageNumberPagination

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["request"] = self.request
        return context


class ChapterViewSet(viewsets.ModelViewSet):
    queryset = Chapter.objects.select_related("subject")
    serializer_class = ChapterSerializer
    permission_classes = [permissions.IsAuthenticated, IsAcademicStaffOrReadOnly]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["subject", "chapter_number"]
    search_fields = ["title", "content", "learning_objectives"]
    ordering_fields = ["subject", "chapter_number", "created_at"]
    ordering = ["subject", "chapter_number"]
    pagination_class = PageNumberPagination

    def get_queryset(self):
        # Scope to the parent subject when routed via /subjects/<pk>/chapters/.
        qs = super().get_queryset()
        subject_pk = self.kwargs.get("subject_pk")
        if subject_pk is not None:
            qs = qs.filter(subject_id=subject_pk)
        return qs

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["subject_id"] = self.kwargs.get("subject_pk")
        return context
