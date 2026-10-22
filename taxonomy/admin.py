from django.contrib import admin

from taxonomy.models import Chapter, Field, Program, Subject, Topic


@admin.register(Field)
class FieldAdmin(admin.ModelAdmin):
    list_display = ["name", "slug", "created_at"]
    search_fields = ["name"]
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Program)
class ProgramAdmin(admin.ModelAdmin):
    list_display = ["name", "code", "field", "is_active", "created_at"]
    list_filter = ["field", "is_active"]
    search_fields = ["name", "code"]
    prepopulated_fields = {"slug": ("name",)}
    list_select_related = ("field",)


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "weight", "is_core", "created_at"]
    list_editable = ["weight"]
    list_filter = ["is_core", "programs"]
    search_fields = ["name", "code"]
    prepopulated_fields = {"slug": ("name",)}
    filter_horizontal = ["programs", "prerequisites"]


@admin.register(Chapter)
class ChapterAdmin(admin.ModelAdmin):
    list_display = [
        "chapter_number",
        "title",
        "subject",
        "weight",
        "estimated_duration_hours",
        "updated_at",
    ]
    list_editable = ["weight"]
    list_filter = ["subject"]
    search_fields = ["title", "subject__name", "subject__code"]
    prepopulated_fields = {"slug": ("title",)}
    list_select_related = ("subject",)


@admin.register(Topic)
class TopicAdmin(admin.ModelAdmin):
    list_display = ["name", "chapter", "order", "updated_at"]
    list_filter = ["chapter__subject"]
    search_fields = ["name", "chapter__title"]
    list_select_related = ("chapter", "chapter__subject")
