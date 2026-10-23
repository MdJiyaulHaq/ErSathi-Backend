# ersathi-backend/study_materials/admin.py

from django.contrib import admin, messages
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.html import format_html
from unfold.admin import ModelAdmin
from unfold.decorators import action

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

    def _toggle(self, request, object_id, active, msg):
        obj = self.get_object(request, object_id)
        obj.is_active = active
        obj.save(update_fields=["is_active", "updated_at"])
        self.message_user(request, msg, messages.SUCCESS)
        referer = request.META.get("HTTP_REFERER", "")
        return redirect(
            referer
            if "/admin/" in referer
            else "admin:study_materials_studymaterial_changelist"
        )

    @action(description="Activate", url_path="activate")
    def activate_detail(self, request, object_id):
        return self._toggle(request, object_id, True, "Material activated.")

    @action(description="Deactivate", url_path="deactivate")
    def deactivate_detail(self, request, object_id):
        return self._toggle(request, object_id, False, "Material deactivated.")

    @admin.display(description="Actions")
    def row_actions(self, obj):
        label = "Deactivate" if obj.is_active else "Activate"
        name = "deactivate_detail" if obj.is_active else "activate_detail"
        return format_html(
            '<a href="{}" data-modal data-title="{} material" '
            'data-confirm="{}" data-message="This changes whether '
            'students can see this material." '
            'class="inline-flex justify-center items-center '
            "px-2 py-1 rounded font-semibold border "
            'border-base-300 text-base-600 hover:bg-base-100" '
            'style="min-width:80px;font-size:11px">{}</a>',
            reverse(f"admin:study_materials_studymaterial_{name}", args=[obj.pk]),
            label,
            label,
            label,
        )

    @admin.display(description="Scope", ordering="chapter")
    def scope(self, obj):
        if obj.chapter_id:
            return f"Ch — {obj.chapter.title}"
        if obj.subject_id:
            return f"Subject — {obj.subject.name}"
        return f"Program — {obj.program.name}"
