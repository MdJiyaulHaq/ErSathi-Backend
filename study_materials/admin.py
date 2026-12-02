# ersathi-backend/study_materials/admin.py

from django.contrib import admin
from django.urls import reverse
from unfold.admin import ModelAdmin
from unfold.decorators import action

from core.admin_helpers import action_chip, modal_attrs, toggle_field

from .models import StudyMaterial


@admin.register(StudyMaterial)
class StudyMaterialAdmin(ModelAdmin):
    list_display = [
        "title",
        "material_type",
        "scope",
        "is_active",
        "created_at",
        "row_actions",
    ]
    list_filter = [
        "material_type",
        "chapter",
        "subject",
        "program",
        "is_active",
        "created_at",
    ]
    search_fields = ["title", "description"]
    readonly_fields = ["created_at", "updated_at"]
    autocomplete_fields = ["chapter", "subject", "program"]
    ordering = ("-created_at",)
    actions_detail = ["activate_detail", "deactivate_detail"]

    class Media:
        js = ("admin/js/action-modal.js",)

    @action(
        description="Activate",
        url_path="activate",
        attrs={
            "data-modal": "",
            "data-title": "Activate material",
            "data-confirm": "Activate",
            "data-message": "This changes whether students can see this material.",
        },
    )
    def activate_detail(self, request, object_id):
        return toggle_field(
            self,
            request,
            object_id,
            "is_active",
            True,
            "Material activated.",
            "admin:study_materials_studymaterial_changelist",
        )

    @action(
        description="Deactivate",
        url_path="deactivate",
        attrs={
            "data-modal": "",
            "data-title": "Deactivate material",
            "data-confirm": "Deactivate",
            "data-message": "This changes whether students can see this material.",
        },
    )
    def deactivate_detail(self, request, object_id):
        return toggle_field(
            self,
            request,
            object_id,
            "is_active",
            False,
            "Material deactivated.",
            "admin:study_materials_studymaterial_changelist",
        )

    @admin.display(description="Actions")
    def row_actions(self, obj):
        label = "Deactivate" if obj.is_active else "Activate"
        name = "deactivate_detail" if obj.is_active else "activate_detail"
        return action_chip(
            reverse(f"admin:study_materials_studymaterial_{name}", args=[obj.pk]),
            label,
            "neutral",
            modal_attrs(
                f"{label} material",
                label,
                "This changes whether students can see this material.",
            ),
            gap=False,
        )

    @admin.display(description="Scope", ordering="chapter")
    def scope(self, obj):
        if obj.chapter_id:
            return f"Ch — {obj.chapter.title}"
        if obj.subject_id:
            return f"Subject — {obj.subject.name}"
        return f"Program — {obj.program.name}"
