from django.db.models import OuterRef, Q, Subquery
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import permissions, viewsets
from rest_framework.filters import OrderingFilter, SearchFilter

from core.pagination import StandardPagination
from core.permissions import IsContentManagerOrReadOnly, is_privileged
from engagement.models import BookmarkedItem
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
    pagination_class = StandardPagination

    def get_queryset(self):
        qs = super().get_queryset()
        if getattr(self, "swagger_fake_view", False):
            return qs.none()
        bookmark_ids = BookmarkedItem.objects.filter(
            user_id=self.request.user.pk,
            study_material_id=OuterRef("pk"),
        ).values("pk")[:1]
        qs = qs.annotate(bookmark_id=Subquery(bookmark_ids))
        if is_privileged(self.request.user):
            # CMs curate the catalog — inactive rows and other
            # programs' materials stay visible (and filterable) to them.
            return qs
        # Students: live materials only, and program-scoped content
        # (syllabi — the CHECK ties program scope to SYLLABUS) must
        # match their own program. A CE student shouldn't get Medical
        # syllabi; subject/chapter materials stay shared by design.
        program_id = getattr(
            getattr(self.request.user, "student_profile", None),
            "program_id",
            None,
        )
        return qs.filter(is_active=True).filter(
            Q(program__isnull=True) | Q(program_id=program_id)
        )

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["request"] = self.request
        return context

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)
