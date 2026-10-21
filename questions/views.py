from django.shortcuts import render
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import permissions, viewsets
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.pagination import PageNumberPagination

from core.permissions import IsAcademicStaffOrReadOnly

from .models import AnswerOption, Question
from .serializers import (
    AnswerOptionSerializer,
    QuestionCreateSerializer,
    QuestionSerializer,
)


# Create your views here.
class QuestionViewSet(viewsets.ModelViewSet):
    queryset = Question.objects.all()
    filter_backends = [DjangoFilterBackend, OrderingFilter, SearchFilter]
    permission_classes = [permissions.IsAuthenticated, IsAcademicStaffOrReadOnly]
    filterset_fields = [
        "subject",
        "chapter",
        "marks",
        "text",
        "explanation",
        "created_by",
        "is_active",
    ]
    ordering_fields = ["created_at", "marks"]
    search_fields = ["text", "explanation", "created_by"]
    pagination_class = PageNumberPagination

    def get_serializer_class(self):
        if self.action == "create":
            return QuestionCreateSerializer
        return QuestionSerializer

    # Note: created_by is assigned inside QuestionCreateSerializer.create()
    # from request context — do NOT also pass it via perform_create
    # (would raise TypeError: multiple values for 'created_by').


class AnswerOptionViewSet(viewsets.ModelViewSet):
    queryset = AnswerOption.objects.select_related("question")
    serializer_class = AnswerOptionSerializer
    permission_classes = [permissions.IsAuthenticated, IsAcademicStaffOrReadOnly]
    filter_backends = [DjangoFilterBackend, OrderingFilter, SearchFilter]
    filterset_fields = [
        "question",
        "is_correct",
    ]
    ordering_fields = ["id"]
    search_fields = ["text", "question__text"]
    pagination_class = PageNumberPagination
