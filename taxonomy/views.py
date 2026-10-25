from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import permissions, viewsets
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.pagination import PageNumberPagination

from core.permissions import IsContentManagerOrReadOnly

from .models import Chapter, Field, Program, Subject, Topic
from .serializers import (
    ChapterSerializer,
    FieldSerializer,
    ProgramSerializer,
    SubjectSerializer,
    TopicSerializer,
)


class FieldViewSet(viewsets.ModelViewSet):
    queryset = Field.objects.all()
    serializer_class = FieldSerializer
    permission_classes = [permissions.IsAuthenticated, IsContentManagerOrReadOnly]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    search_fields = ["name", "description"]
    ordering_fields = ["name", "created_at"]
    ordering = ["name"]
    pagination_class = PageNumberPagination


class ProgramViewSet(viewsets.ModelViewSet):
    queryset = Program.objects.select_related("field")
    serializer_class = ProgramSerializer
    permission_classes = [permissions.IsAuthenticated, IsContentManagerOrReadOnly]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["field", "is_active"]
    search_fields = ["name", "code", "description"]
    ordering_fields = ["name", "code", "created_at"]
    ordering = ["field__name", "name"]
    pagination_class = PageNumberPagination


class SubjectViewSet(viewsets.ModelViewSet):
    queryset = Subject.objects.prefetch_related("programs", "prerequisites")
    serializer_class = SubjectSerializer
    permission_classes = [permissions.IsAuthenticated, IsContentManagerOrReadOnly]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["programs", "is_core"]
    search_fields = ["name", "description", "code"]
    ordering_fields = ["name", "code", "created_at"]
    ordering = ["code"]
    pagination_class = PageNumberPagination


class ChapterViewSet(viewsets.ModelViewSet):
    queryset = Chapter.objects.select_related("subject").prefetch_related("topics")
    serializer_class = ChapterSerializer
    permission_classes = [permissions.IsAuthenticated, IsContentManagerOrReadOnly]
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


# The nested route carries /subjects/<subject_pk>/chapters/<chapter_pk>/ —
# subject_pk isn't a Topic field, so spectacular can't derive its type.
# Declare it once for every action rather than six inline lists.
_TOPIC_PATH_PARAMS = [
    OpenApiParameter("subject_pk", int, OpenApiParameter.PATH),
]


@extend_schema_view(
    list=extend_schema(parameters=_TOPIC_PATH_PARAMS),
    retrieve=extend_schema(parameters=_TOPIC_PATH_PARAMS),
    create=extend_schema(parameters=_TOPIC_PATH_PARAMS),
    update=extend_schema(parameters=_TOPIC_PATH_PARAMS),
    partial_update=extend_schema(parameters=_TOPIC_PATH_PARAMS),
    destroy=extend_schema(parameters=_TOPIC_PATH_PARAMS),
)
class TopicViewSet(viewsets.ModelViewSet):
    queryset = Topic.objects.select_related("chapter", "chapter__subject")
    serializer_class = TopicSerializer
    permission_classes = [permissions.IsAuthenticated, IsContentManagerOrReadOnly]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["chapter", "order"]
    search_fields = ["name", "description"]
    ordering_fields = ["order", "name", "created_at"]
    ordering = ["order", "name"]
    pagination_class = PageNumberPagination

    def get_queryset(self):
        # Scope to the parent chapter when routed via /chapters/<pk>/topics/.
        qs = super().get_queryset()
        chapter_pk = self.kwargs.get("chapter_pk")
        if chapter_pk is not None:
            qs = qs.filter(chapter_id=chapter_pk)
        return qs

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["chapter_id"] = self.kwargs.get("chapter_pk")
        return context
