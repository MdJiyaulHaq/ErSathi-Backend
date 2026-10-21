from datetime import timedelta

from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.response import Response

from core.permissions import IsAcademicStaffOrReadOnly, IsOwnerReadOnlyOrStaff

from .models import Exam, ExamAttempt
from .serializers import ExamAttemptSerializer, ExamSerializer


class ExamViewSet(viewsets.ModelViewSet):
    queryset = Exam.objects.all()
    serializer_class = ExamSerializer
    permission_classes = [permissions.IsAuthenticated, IsAcademicStaffOrReadOnly]
    filter_backends = [SearchFilter, OrderingFilter, DjangoFilterBackend]
    search_fields = ["title", "exam_type", "subject__name"]
    ordering_fields = ["start_date", "created_at"]
    ordering = ["start_date", "passing_score", "duration", "created_at"]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)

    # Starting an exam is a student action — the viewset's
    # IsAcademicStaffOrReadOnly would 403 any POST, so the action
    # needs its own permission override.
    @action(
        detail=True,
        methods=["post"],
        url_path="start",
        url_name="start-exam",
        permission_classes=[permissions.IsAuthenticated],
    )
    def start_exam(self, request, pk=None):
        exam = self.get_object()
        user = request.user

        # Check if the user has already attempted this exam
        if ExamAttempt.objects.filter(exam=exam, student=user).exists():
            return Response(
                {"detail": "You have already attempted this exam."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        start_time = timezone.now()
        end_time = start_time + timedelta(minutes=exam.duration)

        attempt = ExamAttempt.objects.create(
            exam=exam,
            student=user,
            start_time=start_time,
            end_time=end_time,
            score=0,  # required field — graded later on submission
        )

        serializer = ExamAttemptSerializer(attempt)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class ExamAttemptViewSet(viewsets.ReadOnlyModelViewSet):
    """Attempts are created exclusively via POST /exams/<pk>/start/.

    Every field is server-controlled — there is no legitimate client
    create/update path, so the viewset exposes only list/retrieve.
    Staff manage attempts via the admin.
    """

    queryset = ExamAttempt.objects.select_related("exam", "exam__subject", "student")
    permission_classes = [permissions.IsAuthenticated, IsOwnerReadOnlyOrStaff]
    serializer_class = ExamAttemptSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ExamAttempt.objects.none()
        qs = super().get_queryset()
        exam_pk = self.kwargs.get("exam_pk")
        if exam_pk is not None:
            qs = qs.filter(exam_id=exam_pk)
        if self.request.user.is_staff:
            return qs
        return qs.filter(student=self.request.user)
