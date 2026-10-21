from django import forms
from django.contrib import admin
from django.utils.translation import gettext_lazy as _
from django_ckeditor_5.widgets import CKEditor5Widget

from .models import Chapter, Subject


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "is_core", "created_at")
    list_filter = ("is_core", "disciplines")
    search_fields = ("name", "code", "description")
    filter_horizontal = ("prerequisites", "disciplines")
    prepopulated_fields = {"slug": ("name",)}
    date_hierarchy = "created_at"


class ChapterAdminForm(forms.ModelForm):
    class Meta:
        model = Chapter
        fields = "__all__"
        widgets = {
            "content": CKEditor5Widget(config_name="default"),
            "learning_objectives": CKEditor5Widget(config_name="default"),
        }


@admin.register(Chapter)
class ChapterAdmin(admin.ModelAdmin):
    form = ChapterAdminForm
    list_display = ("title", "subject", "chapter_number", "estimated_duration_hours")
    list_filter = ("subject", "created_at")
    search_fields = ("title", "content", "learning_objectives")
    prepopulated_fields = {"slug": ("title",)}
    autocomplete_fields = ["subject"]
    list_per_page = 20

    fieldsets = (
        (None, {"fields": ("subject", "title", "slug", "chapter_number")}),
        (_("Content"), {"fields": ("content", "video_url", "learning_objectives")}),
        (
            _("Duration"),
            {"fields": ("estimated_duration_hours",), "classes": ("collapse",)},
        ),
    )
