import django_filters
from django.db.models import Q

from study_materials.models import StudyMaterial


class StudyMaterialFilter(django_filters.FilterSet):
    """`?subject=N` matches subject-scoped materials AND chapter
    materials whose parent subject is N — the browse UI filters by
    subject without hiding chapter-level content underneath it."""

    subject = django_filters.NumberFilter(method="filter_subject")

    def filter_subject(self, queryset, name, value):
        return queryset.filter(
            Q(subject_id=value) | Q(chapter__subject_id=value)
        ).distinct()

    class Meta:
        model = StudyMaterial
        fields = {
            "material_type": ["exact"],
            "chapter": ["exact"],
            "program": ["exact"],
            "is_active": ["exact"],
        }
