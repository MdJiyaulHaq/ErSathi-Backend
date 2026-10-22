from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import permissions, viewsets
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.pagination import PageNumberPagination

from core.permissions import IsAdminOrReadOnly, IsOwnerOrStaff

from .models import LikedItem, Tag, UserNote
from .serializers import LikedItemSerializer, TagSerializer, UserNoteSerializer


class TagViewSet(viewsets.ModelViewSet):
    queryset = Tag.objects.all()
    serializer_class = TagSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminOrReadOnly]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["label", "slug"]
    search_fields = ["label", "slug"]
    ordering_fields = ["created_at", "slug"]
    pagination_class = PageNumberPagination


class LikedItemViewSet(viewsets.ModelViewSet):
    """Likes are user-owned: everyone manages their own, staff sees all."""

    queryset = LikedItem.objects.select_related("user", "content_type")
    serializer_class = LikedItemSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["content_type", "object_id"]
    search_fields = ["user__username"]
    ordering_fields = ["created_at"]
    ordering = ["-created_at"]
    pagination_class = PageNumberPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return LikedItem.objects.none()
        qs = super().get_queryset()
        if self.request.user.is_staff:
            return qs
        return qs.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class UserNoteViewSet(viewsets.ModelViewSet):
    """Personal notes — owners manage their own, staff can audit."""

    queryset = UserNote.objects.select_related("user", "question", "topic")
    serializer_class = UserNoteSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrStaff]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["question", "topic"]
    search_fields = ["body", "question__text", "topic__name"]
    ordering_fields = ["created_at", "updated_at"]
    ordering = ["-updated_at"]
    pagination_class = PageNumberPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return UserNote.objects.none()
        qs = super().get_queryset()
        if self.request.user.is_staff:
            return qs
        return qs.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)
