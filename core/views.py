from django.shortcuts import render
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.decorators import action
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet

from core.models import StudentProfile
from core.serializers import StudentProfileSerializer

from .permissions import IsOwnerOrStaff


# Create your views here.
def home(request):
    return render(request, "home.html")


class StudentProfileViewSet(ModelViewSet):
    queryset = StudentProfile.objects.select_related("user", "program")
    serializer_class = StudentProfileSerializer
    permission_classes = [IsAuthenticated, IsOwnerOrStaff]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["program"]
    search_fields = ["user__username", "user__email"]
    ordering_fields = ["user__date_joined", "user__first_name", "user__last_name"]
    ordering = ["user__date_joined"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return StudentProfile.objects.none()
        if self.request.user.is_staff:
            return super().get_queryset()
        return super().get_queryset().filter(user=self.request.user)

    @action(detail=False, methods=["GET", "PUT", "PATCH", "OPTIONS"])
    def me(self, request):
        user_id = request.user.id
        if request.method == "GET":
            try:
                student = StudentProfile.objects.get(user_id=user_id)
                serializer = StudentProfileSerializer(student)
                return Response(serializer.data)
            except StudentProfile.DoesNotExist:
                return Response({"detail": "Profile not found."}, status=404)

        elif request.method in ["PUT", "PATCH"]:
            try:
                student = StudentProfile.objects.get(user_id=user_id)
                serializer = StudentProfileSerializer(
                    student, data=request.data, partial=True
                )
                serializer.is_valid(raise_exception=True)
                serializer.save()
                return Response(serializer.data)
            except StudentProfile.DoesNotExist:
                return Response({"detail": "Profile not found."}, status=404)
