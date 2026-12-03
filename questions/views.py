import heapq
import math
import random

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import permissions, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.response import Response

from core.onboarding import require_student_profile
from core.pagination import StandardPagination
from core.permissions import (
    IsContentManagerOrContributor,
    IsContentManagerOrReadOnly,
    is_privileged,
)

from .models import AnswerOption, Question, QuestionStem
from .serializers import (
    AnswerOptionSerializer,
    QuestionCreateSerializer,
    QuestionReviewSerializer,
    QuestionSerializer,
    QuestionStemSerializer,
)


class QuestionViewSet(viewsets.ModelViewSet):
    """Question bank.  Students see only published questions; staff see
    everything and drive the review workflow via actions."""

    queryset = Question.objects.select_related(
        "chapter", "chapter__subject", "topic", "stem", "created_by"
    ).prefetch_related("options")
    filter_backends = [DjangoFilterBackend, OrderingFilter, SearchFilter]
    permission_classes = [
        permissions.IsAuthenticated,
        IsContentManagerOrContributor,
    ]
    filterset_fields = [
        "chapter",
        "chapter__subject",
        "chapter__subject__programs",
        "topic",
        "question_type",
        "difficulty",
        "status",
        "marks",
        "created_by",
    ]
    ordering_fields = ["created_at", "updated_at", "difficulty", "marks"]
    ordering = ["-created_at"]
    search_fields = ["text", "explanation"]
    pagination_class = StandardPagination

    def get_queryset(self):
        qs = super().get_queryset()
        if getattr(self, "swagger_fake_view", False):
            return Question.objects.none()
        if is_privileged(self.request.user):
            return qs
        # Students: published questions + their own drafts (authors-to-be).
        from django.db.models import Q

        return qs.filter(
            Q(status=Question.Status.PUBLISHED) | Q(created_by=self.request.user)
        )

    def get_serializer_class(self):
        if self.action == "create":
            return QuestionCreateSerializer
        return QuestionSerializer

    @action(detail=False, methods=["get"])
    def practice(self, request):
        """Random published draw scoped to the student's program.

        ?count=N (1-50, default 10) plus optional &subject=<id> /
        &chapter=<id> narrowing for subject-wise and chapter-wise
        practice. The draw is weighted by marks weightage — each
        question's weight is chapter.weight x subject.weight, so a
        program-wide draw mirrors the syllabus split (chapter-wise
        mode reduces to a uniform draw within the single chapter).
        Onboarding is mandatory — profile-less student accounts get
        400 needs_onboarding rather than an unscoped draw. Privileged
        users get the full-bank preview.
        """
        try:
            count = int(request.query_params.get("count", 10))
        except ValueError:
            count = 10
        count = max(1, min(50, count))

        qs = self.get_queryset().filter(status=Question.Status.PUBLISHED)

        # Privileged users preview the full bank — program scoping
        # is meaningless for them and they carry no profile.
        if is_privileged(request.user):
            profile = None
        else:
            profile = require_student_profile(request.user)
        if profile is not None:
            # M2M join can duplicate rows for cross-listed subjects.
            qs = qs.filter(chapter__subject__programs=profile.program).distinct()

        subject_id = request.query_params.get("subject")
        if subject_id:
            qs = qs.filter(chapter__subject_id=subject_id)
        chapter_id = request.query_params.get("chapter")
        if chapter_id:
            qs = qs.filter(chapter_id=chapter_id)

        # Exponential-race weighted sampling keeps only the best `count`
        # candidates while streaming the pool, rather than repeatedly
        # removing entries from a full in-memory list.
        sample: list[tuple[float, int]] = []
        candidates = qs.values_list(
            "id", "chapter__weight", "chapter__subject__weight"
        ).iterator(chunk_size=2000)
        for question_id, chapter_weight, subject_weight in candidates:
            weight = chapter_weight * subject_weight
            if weight <= 0:
                continue
            key = -math.log(random.random() or 2**-53) / weight
            entry = (-key, question_id)
            if len(sample) < count:
                heapq.heappush(sample, entry)
            elif entry > sample[0]:
                heapq.heapreplace(sample, entry)

        picked = [
            question_id for _negative_key, question_id in sorted(sample, reverse=True)
        ]

        by_id = {q.id: q for q in qs.filter(pk__in=picked)}
        questions = [by_id[i] for i in picked if i in by_id]
        serializer = self.get_serializer(questions, many=True)
        return Response(serializer.data)

    # Note: created_by is assigned inside QuestionCreateSerializer.create()
    # from request context — do NOT also pass it via perform_create.

    def perform_create(self, serializer):
        # Daily contribution cap by role tier (10 unverified / 20 verified;
        # staff unlimited). Lock the contributor row through save so
        # simultaneous API/admin submissions cannot exceed the cap.
        # The limits module raises Django's
        # ValidationError — translate so the API returns 400, not 500.
        from core.contribution_limits import enforce_contribution_cap

        try:
            with transaction.atomic():
                get_user_model().objects.select_for_update().get(
                    pk=self.request.user.pk
                )
                enforce_contribution_cap(self.request.user)
                serializer.save()
        except ValidationError as exc:
            raise serializers.ValidationError(
                getattr(exc, "message_dict", {"detail": exc.messages})
            )

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        """Draft -> in review."""
        question = self.get_object()
        try:
            question.submit_for_review()
        except ValidationError as exc:
            return Response(exc.message_dict, status=status.HTTP_400_BAD_REQUEST)
        serializer = self.get_serializer(question)
        return Response(serializer.data)

    @action(detail=True, methods=["get", "post"])
    def reviews(self, request, pk=None):
        """GET: the review audit log. POST: record a gate decision."""
        question = self.get_object()
        if request.method == "GET":
            reviews = question.reviews.select_related("reviewer")
            serializer = QuestionReviewSerializer(reviews, many=True)
            return Response(serializer.data)

        serializer = QuestionReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            review = question.record_review(
                reviewer=request.user,
                decision=serializer.validated_data["decision"],
                comment=serializer.validated_data.get("comment", ""),
            )
        except ValidationError as exc:
            return Response(exc.message_dict, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            QuestionReviewSerializer(review).data, status=status.HTTP_201_CREATED
        )


class QuestionStemViewSet(viewsets.ModelViewSet):
    queryset = QuestionStem.objects.select_related("created_by")
    serializer_class = QuestionStemSerializer
    permission_classes = [permissions.IsAuthenticated, IsContentManagerOrReadOnly]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    search_fields = ["title", "content"]
    ordering_fields = ["created_at", "updated_at"]
    ordering = ["-created_at"]
    pagination_class = StandardPagination


class AnswerOptionViewSet(viewsets.ModelViewSet):
    queryset = AnswerOption.objects.select_related("question")
    serializer_class = AnswerOptionSerializer
    permission_classes = [permissions.IsAuthenticated, IsContentManagerOrReadOnly]
    filter_backends = [DjangoFilterBackend, OrderingFilter, SearchFilter]
    filterset_fields = ["question", "is_correct", "shuffle"]
    ordering_fields = ["id", "position"]
    ordering = ["position", "id"]
    search_fields = ["text", "question__text"]
    pagination_class = StandardPagination
