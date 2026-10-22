from django.contrib import admin
from django.utils.translation import gettext_lazy as _

from .models import Exam, ExamAttempt, ExamSection, SectionItem, SectionPool


class SectionItemInline(admin.TabularInline):
    model = SectionItem
    extra = 1
    raw_id_fields = ("question",)


class SectionPoolInline(admin.TabularInline):
    model = SectionPool
    extra = 1
    filter_horizontal = ("chapters", "topics")


@admin.register(ExamSection)
class ExamSectionAdmin(admin.ModelAdmin):
    list_display = ("title", "exam", "kind", "position")
    list_filter = ("kind",)
    search_fields = ("title", "exam__title")
    list_select_related = ("exam",)

    def get_inlines(self, request, obj=None):
        if obj and obj.kind == ExamSection.Kind.FIXED:
            return [SectionItemInline]
        if obj and obj.kind == ExamSection.Kind.POOL:
            return [SectionPoolInline]
        return [SectionItemInline, SectionPoolInline]


@admin.register(Exam)
class ExamAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "exam_type",
        "program",
        "duration",
        "pass_score",
        "scoring_rule",
        "max_attempts",
        "is_open_display",
        "created_at",
    )
    list_filter = ("exam_type", "program", "scoring_rule", "feedback_mode")
    search_fields = ("title", "description")
    list_select_related = ("program",)
    ordering = ("-created_at",)

    @admin.display(description="Open", boolean=True)
    def is_open_display(self, obj):
        return obj.is_open


@admin.register(ExamAttempt)
class ExamAttemptAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "exam",
        "attempt_no",
        "status",
        "raw_score",
        "score_percentage_display",
        "started_at",
        "submitted_at",
    )
    list_filter = ("exam", "status", "mode")
    search_fields = ("user__username", "user__email", "exam__title")
    readonly_fields = (
        "user",
        "exam",
        "attempt_no",
        "seed",
        "started_at",
        "submitted_at",
        "raw_score",
        "status",
        "created_at",
        "updated_at",
    )
    date_hierarchy = "started_at"
    list_select_related = ("exam", "user")

    def has_add_permission(self, request):
        return False

    @admin.display(description=_("Score %"))
    def score_percentage_display(self, obj):
        pct = obj.score_percentage
        return f"{pct:.1f}%" if pct is not None else "—"
