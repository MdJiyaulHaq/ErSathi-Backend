from django.contrib import admin
from django.utils.translation import gettext_lazy as _

from .models import (
    ChapterProgress,
    QuestionAttempt,
    ReviewCard,
    ReviewLog,
    SkillMastery,
    StudyGoal,
)


@admin.register(ChapterProgress)
class ChapterProgressAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "chapter",
        "completion_percentage",
        "start_date",
        "completion_date",
        "last_accessed",
    )
    list_filter = ("completion_date", "start_date", "chapter__subject")
    search_fields = (
        "user__username",
        "user__email",
        "chapter__title",
        "chapter__subject__name",
    )
    raw_id_fields = ("user", "chapter")
    list_editable = ("completion_percentage",)
    date_hierarchy = "start_date"

    fieldsets = (
        (_("Learner"), {"fields": ("user", "chapter")}),
        (_("Progress"), {"fields": ("completion_percentage", "completion_date")}),
        (
            _("Timestamps"),
            {"fields": ("start_date", "last_accessed"), "classes": ("collapse",)},
        ),
    )
    readonly_fields = ("start_date", "last_accessed")

    def has_add_permission(self, request):
        return False


@admin.register(QuestionAttempt)
class QuestionAttemptAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "question",
        "is_correct",
        "source",
        "answered_at",
    )
    list_filter = ("is_correct", "source", "answered_at")
    search_fields = (
        "user__username",
        "user__email",
        "question__text",
    )
    raw_id_fields = ("user", "question", "selected_answer")
    readonly_fields = ("answered_at",)
    date_hierarchy = "answered_at"

    fieldsets = (
        (_("Attempt Information"), {"fields": ("user", "question")}),
        (_("Answer"), {"fields": ("selected_answer", "is_correct", "source")}),
        (_("Performance"), {"fields": ("answered_at", "time_taken")}),
    )

    def has_add_permission(self, request):
        return False

    def get_readonly_fields(self, request, obj=None):
        if obj:  # Editing an existing object
            return self.readonly_fields + (
                "user",
                "question",
                "is_correct",
            )
        return self.readonly_fields


@admin.register(SkillMastery)
class SkillMasteryAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "topic",
        "level",
        "mastery_points",
        "questions_attempted",
        "questions_correct",
        "last_reviewed_at",
    )
    list_filter = ("level",)
    search_fields = ("user__username", "topic__name")
    raw_id_fields = ("user", "topic")
    list_select_related = ("user", "topic")

    def has_add_permission(self, request):
        return False


@admin.register(ReviewCard)
class ReviewCardAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "question",
        "due_at",
        "interval_days",
        "ease_factor",
        "reps",
        "lapses",
    )
    list_filter = ("interval_days",)
    search_fields = ("user__username", "question__text")
    raw_id_fields = ("user", "question")
    date_hierarchy = "due_at"

    def has_add_permission(self, request):
        return False


@admin.register(ReviewLog)
class ReviewLogAdmin(admin.ModelAdmin):
    list_display = (
        "card",
        "rating",
        "is_correct",
        "source",
        "reviewed_at",
    )
    list_filter = ("rating", "source", "is_correct")
    search_fields = ("card__question__text",)
    raw_id_fields = ("card", "selected_option")
    date_hierarchy = "reviewed_at"

    def has_add_permission(self, request):
        return False


@admin.register(StudyGoal)
class StudyGoalAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "daily_question_target",
        "is_active",
        "updated_at",
    )
    list_filter = ("is_active", "daily_question_target")
    search_fields = ("user__username", "user__email")
    raw_id_fields = ("user",)
    list_editable = ("daily_question_target", "is_active")
