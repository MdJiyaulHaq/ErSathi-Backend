from django.core.exceptions import ValidationError
from django.db.models import Q
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from core.onboarding import require_student_profile
from core.permissions import IsContentManagerOrReadOnly, IsOwnerOrStaff, is_privileged
from questions.models import AnswerOption

from .models import Exam, ExamAttempt, ExamSection
from .serializers import (
    AnswerInputSerializer,
    ExamAttemptSerializer,
    ExamSectionSerializer,
    ExamSerializer,
)


class ExamViewSet(viewsets.ModelViewSet):
    queryset = Exam.objects.select_related("program", "created_by").prefetch_related(
        "sections__items", "sections__pools__chapters", "sections__pools__topics"
    )
    serializer_class = ExamSerializer
    permission_classes = [permissions.IsAuthenticated, IsContentManagerOrReadOnly]
    filter_backends = [SearchFilter, OrderingFilter, DjangoFilterBackend]
    filterset_fields = ["exam_type", "program", "pass_score"]
    search_fields = ["title", "description"]
    ordering_fields = ["created_at", "opens_at", "closes_at", "duration"]
    ordering = ["-created_at"]
    pagination_class = PageNumberPagination

    def get_queryset(self):
        qs = super().get_queryset()
        if getattr(self, "swagger_fake_view", False):
            return qs.none()
        if is_privileged(self.request.user):
            return qs
        # Exams are program-bound — students see their own program's
        # plus field-wide (program-less) ones. Profile-less accounts
        # get 400 needs_onboarding rather than an unscoped list.
        profile = require_student_profile(self.request.user)
        return qs.filter(Q(program=profile.program) | Q(program__isnull=True))

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)

    # Starting an exam is a student action — the viewset's
    # IsContentManagerOrReadOnly would 403 any POST, so the action
    # carries its own permission override.
    @action(
        detail=True,
        methods=["post"],
        url_path="start",
        url_name="start-exam",
        permission_classes=[permissions.IsAuthenticated],
    )
    def start(self, request, pk=None):
        """Create an attempt; the paper is drawn and frozen from a seed."""
        exam = self.get_object()
        mode = request.data.get("mode", exam.feedback_mode)
        if mode not in {choice for choice, _ in Exam.FeedbackMode.choices}:
            return Response(
                {"mode": "Invalid feedback mode."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            attempt = exam.start_attempt(request.user, mode=mode)
        except ValidationError as exc:
            return Response(exc.message_dict, status=status.HTTP_400_BAD_REQUEST)
        serializer = ExamAttemptSerializer(attempt)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class ExamSectionViewSet(viewsets.ModelViewSet):
    """Staff CRUD for exam sections, nested under their exam."""

    queryset = ExamSection.objects.select_related("exam").prefetch_related(
        "items__question", "pools__chapters", "pools__topics"
    )
    serializer_class = ExamSectionSerializer
    permission_classes = [permissions.IsAuthenticated, IsContentManagerOrReadOnly]
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_fields = ["kind"]
    ordering_fields = ["position"]
    ordering = ["position"]

    def get_queryset(self):
        qs = super().get_queryset()
        if getattr(self, "swagger_fake_view", False):
            return ExamSection.objects.none()
        exam_pk = self.kwargs.get("exam_pk")
        if exam_pk is not None:
            qs = qs.filter(exam_id=exam_pk)
        return qs

    def perform_create(self, serializer):
        serializer.save(exam_id=self.kwargs["exam_pk"])


class ExamAttemptViewSet(viewsets.ReadOnlyModelViewSet):
    """Attempts are created exclusively via POST /exams/<pk>/start/."""

    queryset = ExamAttempt.objects.select_related("exam", "user").prefetch_related(
        "paper__question__options"
    )
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]
    serializer_class = ExamAttemptSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ExamAttempt.objects.none()
        qs = super().get_queryset()
        exam_pk = self.kwargs.get("exam_pk")
        if exam_pk is not None:
            qs = qs.filter(exam_id=exam_pk)
        if is_privileged(self.request.user):
            return qs
        return qs.filter(user=self.request.user)

    @action(detail=True, methods=["post"])
    def answer(self, request, exam_pk=None, pk=None):
        """Record the answer for one paper slot."""
        attempt = self.get_object()
        serializer = AnswerInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        option = None
        option_id = serializer.validated_data.get("selected_option")
        if option_id is not None:
            option = AnswerOption.objects.filter(pk=option_id).first()
            if option is None:
                return Response(
                    {"selected_option": "No such option."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        try:
            item, is_correct = attempt.record_answer(
                slot=serializer.validated_data["slot"],
                selected_option=option,
                time_taken=serializer.validated_data.get("time_taken"),
            )
        except ValidationError as exc:
            return Response(exc.message_dict, status=status.HTTP_400_BAD_REQUEST)
        data = {"slot": item.slot, "answered_at": item.answered_at}
        if is_correct is not None:
            # tutor mode: immediate correctness + reveal
            data["is_correct"] = is_correct
            data["correct_option"] = (
                item.question.options.filter(is_correct=True)
                .values_list("id", flat=True)
                .first()
            )
            data["explanation"] = item.question.explanation or None
        return Response(data)

    @action(detail=True, methods=["post"])
    def submit(self, request, exam_pk=None, pk=None):
        """Grade the frozen paper and complete the attempt."""
        attempt = self.get_object()
        try:
            attempt.submit()
        except ValidationError as exc:
            return Response(exc.message_dict, status=status.HTTP_400_BAD_REQUEST)
        serializer = ExamAttemptSerializer(attempt)
        return Response(serializer.data)
