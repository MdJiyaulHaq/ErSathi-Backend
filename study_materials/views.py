from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import permissions, viewsets
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.pagination import PageNumberPagination

from core.permissions import IsContentManagerOrReadOnly
from study_materials.models import StudyMaterial

from .filters import StudyMaterialFilter
from .serializers import StudyMaterialSerializer


class StudyMaterialViewSet(viewsets.ModelViewSet):
    queryset = StudyMaterial.objects.select_related(
        "chapter", "chapter__subject", "subject", "program", "created_by"
    )
    serializer_class = StudyMaterialSerializer
    permission_classes = [permissions.IsAuthenticated, IsContentManagerOrReadOnly]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_class = StudyMaterialFilter
    search_fields = ["title", "description"]
    ordering_fields = ["created_at", "updated_at"]
    # Default ordering — pagination over an unordered queryset is
    # non-deterministic (and DRF warns about it).
    ordering = ["-created_at"]
    pagination_class = PageNumberPagination

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["request"] = self.request
        return context

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)
