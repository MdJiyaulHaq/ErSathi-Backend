from django.core.exceptions import ValidationError
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import permissions, viewsets
from rest_framework.decorators import action
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.response import Response

from core.date_ranges import local_date_bounds
from core.onboarding import require_student_profile
from core.pagination import StandardPagination
from core.permissions import IsOwnerOrStaff, IsOwnerReadOnlyOrStaff, is_privileged
from progress.models import (
    ChapterProgress,
    PracticeSession,
    QuestionAttempt,
    ReviewCard,
    SkillMastery,
    StudyGoal,
)
from progress.services import due_review_cards

from .serializers import (
    ChapterProgressSerializer,
    PracticeSessionSerializer,
    QuestionAttemptSerializer,
    ReviewCardSerializer,
    SkillMasterySerializer,
    StudyGoalSerializer,
)


class QuestionAttemptViewSet(viewsets.ModelViewSet):
    queryset = QuestionAttempt.objects.select_related(
        "user", "question", "selected_answer"
    ).prefetch_related("question__options")
    serializer_class = QuestionAttemptSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerReadOnlyOrStaff]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["user", "question", "is_correct", "source", "answered_at"]
    search_fields = ["user__username", "question__text"]
    ordering_fields = ["answered_at", "time_taken"]
    ordering = ["-answered_at"]
    pagination_class = StandardPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return QuestionAttempt.objects.none()
        if is_privileged(self.request.user):
            return super().get_queryset()
        return super().get_queryset().filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class PracticeSessionViewSet(viewsets.ModelViewSet):
    """A practice sitting: create at start, link attempts, finish or
    abandon at the end. Scorecard fields derive from linked attempts."""

    serializer_class = PracticeSessionSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_fields = ["subject", "chapter", "topic", "status"]
    ordering_fields = ["started_at", "completed_at"]
    ordering = ["-started_at"]
    pagination_class = StandardPagination
    http_method_names = ["get", "post", "head", "options"]  # immutable rows

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return PracticeSession.objects.none()
        return (
            PracticeSession.objects.filter(user=self.request.user)
            .select_related("subject", "chapter", "topic")
            .prefetch_related("attempts")
        )

    def list(self, request, *args, **kwargs):
        # History shows only finished sittings: an open one the user is
        # actively answering can't be resumable-zombie anyway, so any
        # in_progress row here is dead — sweep before serializing.
        PracticeSession.abandon_open(request.user)
        return super().list(request, *args, **kwargs)

    def create(self, request, *args, **kwargs):
        # Gate BEFORE serializer validation — a profile-less account
        # should hear needs_onboarding, not field errors. Privileged
        # users are exempt (they carry no profile).
        if not is_privileged(request.user):
            require_student_profile(request.user)
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        # A new sitting supersedes any still-open one (same zombie rule
        # as list): e.g. deep-link or preset start while another tab's
        # session is open.
        PracticeSession.abandon_open(self.request.user)
        profile = getattr(self.request.user, "student_profile", None)
        serializer.save(
            user=self.request.user,
            feedback_immediately=(
                profile.show_feedback_immediately if profile else True
            ),
        )

    @action(detail=True, methods=["post"])
    def finish(self, request, pk=None):
        session = self.get_object()
        try:
            session.finish()
        except ValidationError as exc:
            return Response(exc.message_dict, status=400)
        return Response(self.get_serializer(session).data)

    @action(detail=True, methods=["post"])
    def abandon(self, request, pk=None):
        session = self.get_object()
        try:
            session.finish(status=PracticeSession.Status.ABANDONED)
        except ValidationError as exc:
            return Response(exc.message_dict, status=400)
        return Response(self.get_serializer(session).data)


class ChapterProgressViewSet(viewsets.ReadOnlyModelViewSet):
    """Derived rollup — recomputed from attempts server-side on every
    practice answer. Clients can read but never write (would drift)."""

    queryset = ChapterProgress.objects.select_related(
        "user", "chapter", "chapter__subject"
    )
    serializer_class = ChapterProgressSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["user", "chapter", "completion_percentage", "completion_date"]
    search_fields = ["chapter__title", "user__username"]
    ordering_fields = ["start_date", "completion_date", "last_accessed"]
    ordering = ["-last_accessed"]
    pagination_class = StandardPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ChapterProgress.objects.none()
        if is_privileged(self.request.user):
            return super().get_queryset()
        return super().get_queryset().filter(user=self.request.user)


class SkillMasteryViewSet(viewsets.ReadOnlyModelViewSet):
    """Mastery is derived from attempts — clients never write it."""

    queryset = SkillMastery.objects.select_related("user", "topic", "topic__chapter")
    serializer_class = SkillMasterySerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_fields = ["user", "topic", "level"]
    ordering_fields = ["mastery_points", "last_reviewed_at"]
    ordering = ["-mastery_points"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return SkillMastery.objects.none()
        if is_privileged(self.request.user):
            return super().get_queryset()
        return super().get_queryset().filter(user=self.request.user)


class ReviewCardViewSet(viewsets.ReadOnlyModelViewSet):
    """Spaced-repetition queue — cards are created and scheduled by the
    practice service, surfaced here for the review session."""

    queryset = ReviewCard.objects.select_related("question", "question__topic")
    serializer_class = ReviewCardSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_fields = ["user", "question"]
    ordering_fields = ["due_at", "reps"]
    ordering = ["due_at"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ReviewCard.objects.none()
        if is_privileged(self.request.user):
            return super().get_queryset()
        return super().get_queryset().filter(user=self.request.user)

    @action(detail=False, methods=["get"])
    def due(self, request):
        """Cards due right now — the spaced-repetition study queue."""
        cards = due_review_cards(request.user)
        serializer = self.get_serializer(cards, many=True)
        return Response(serializer.data)


class StudyGoalViewSet(viewsets.ModelViewSet):
    """One daily-goal row per user — creating twice updates instead of
    erroring (upsert), since there's nothing to choose between rows."""

    serializer_class = StudyGoalSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_fields = ["user", "is_active", "daily_question_target"]
    ordering_fields = ["updated_at"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return StudyGoal.objects.none()
        qs = StudyGoal.objects.select_related("user")
        if is_privileged(self.request.user):
            return qs
        return qs.filter(user=self.request.user)

    def create(self, request, *args, **kwargs):
        # Idempotent upsert — OneToOne makes a second POST meaningless.
        from rest_framework import status as drf_status

        goal, created = StudyGoal.objects.get_or_create(
            user=request.user,
            defaults={
                "daily_question_target": request.data.get("daily_question_target", 20)
            },
        )
        if not created:
            for field in ("daily_question_target", "is_active"):
                if field in request.data:
                    setattr(goal, field, request.data[field])
            goal.save()
        serializer = self.get_serializer(goal)
        return Response(
            serializer.data,
            status=drf_status.HTTP_201_CREATED if created else drf_status.HTTP_200_OK,
        )

    @action(detail=False, methods=["get"])
    def today(self, request):
        """Today's progress against the daily target, derived live from
        the append-only practice log — it can never drift out of sync."""
        from django.utils import timezone

        goal, _ = StudyGoal.objects.get_or_create(user=request.user)
        today = timezone.localdate()
        start, end = local_date_bounds(today)
        attempts = QuestionAttempt.objects.filter(
            user=request.user, answered_at__gte=start, answered_at__lt=end
        )
        answered = attempts.count()
        correct = attempts.filter(is_correct=True).count()
        target = goal.daily_question_target
        return Response(
            {
                "date": today,
                "target": target,
                "answered": answered,
                "correct": correct,
                "remaining": max(0, target - answered),
                "goal_met": answered >= target,
                "is_active": goal.is_active,
            }
        )
