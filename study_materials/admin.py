# ersathi-backend/study_materials/admin.py

from django.contrib import admin

from .models import StudyMaterial


@admin.register(StudyMaterial)
class StudyMaterialAdmin(admin.ModelAdmin):
    list_display = ["title", "material_type", "scope", "created_at"]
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

    @admin.display(description="Scope", ordering="chapter")
    def scope(self, obj):
        if obj.chapter_id:
            return f"Ch — {obj.chapter.title}"
        if obj.subject_id:
            return f"Subject — {obj.subject.name}"
        return f"Program — {obj.program.name}"
