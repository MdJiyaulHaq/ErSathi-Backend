from django.contrib import admin
from django.core.exceptions import ValidationError
from django.forms.models import BaseInlineFormSet

from .models import AnswerOption, Question, QuestionReview, QuestionStem


class AnswerOptionInlineFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        valid_forms = [
            form
            for form in self.forms
            if not form.cleaned_data.get("DELETE", False)
            and form.cleaned_data.get("text")
        ]
        if not (2 <= len(valid_forms) <= 8):
            raise ValidationError("Between 2 and 8 answer options are required.")

        correct_answers = [
            form for form in valid_forms if form.cleaned_data.get("is_correct")
        ]
        if len(correct_answers) != 1:
            raise ValidationError(
                "Exactly one answer option must be marked as correct."
            )


class AnswerOptionInline(admin.TabularInline):
    model = AnswerOption
    extra = 4
    formset = AnswerOptionInlineFormSet


class QuestionReviewInline(admin.TabularInline):
    model = QuestionReview
    extra = 0
    can_delete = False
    readonly_fields = ["step", "reviewer", "decision", "comment", "created_at"]
    fields = ["step", "reviewer", "decision", "comment", "created_at"]

    def has_add_permission(self, request, obj=None):
        return False  # reviews are recorded via the workflow only


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = [
        "text",
        "question_type",
        "chapter",
        "difficulty",
        "marks",
        "status",
        "created_at",
    ]
    list_filter = ["status", "question_type", "difficulty", "chapter"]
    search_fields = ["text", "explanation"]
    inlines = [AnswerOptionInline, QuestionReviewInline]
    readonly_fields = [
        "created_at",
        "updated_at",
        "difficulty_score",
        "supersedes",
    ]
    list_select_related = ("chapter", "chapter__subject")


@admin.register(QuestionStem)
class QuestionStemAdmin(admin.ModelAdmin):
    list_display = ["title", "created_by", "created_at"]
    search_fields = ["title", "content"]
    list_select_related = ("created_by",)


@admin.register(QuestionReview)
class QuestionReviewAdmin(admin.ModelAdmin):
    list_display = ["question", "step", "reviewer", "decision", "created_at"]
    list_filter = ["step", "decision"]
    search_fields = ["question__text", "comment"]
    list_select_related = ("question", "reviewer")
