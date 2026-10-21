from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import permissions, viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated

from core.permissions import IsOwnerOrStaff

from .models import LikedItem
from .serializers import LikedItemSerializer


class LikedItemViewSet(viewsets.ModelViewSet):
    queryset = LikedItem.objects.select_related("student", "student__user")
    serializer_class = LikedItemSerializer
    permission_classes = [IsAuthenticated, IsOwnerOrStaff]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["content_type", "object_id"]
    search_fields = ["student__user__username"]
    ordering_fields = ["created_at"]
    ordering = ["-created_at"]
    pagination_class = PageNumberPagination

    def _profile_or_none(self):
        return getattr(self.request.user, "student_profile", None)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return LikedItem.objects.none()
        if self.request.user.is_staff:
            return LikedItem.objects.all()
        profile = self._profile_or_none()
        if profile is None:
            return LikedItem.objects.none()
        return LikedItem.objects.filter(student=profile)

    def perform_create(self, serializer):
        profile = self._profile_or_none()
        if profile is None:
            raise PermissionDenied("Complete your student profile before liking items.")
        serializer.save(student=profile)
