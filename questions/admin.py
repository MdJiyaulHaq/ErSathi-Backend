from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.forms.models import BaseInlineFormSet
from django.shortcuts import render

from core.permissions import is_privileged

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
    """Question-bank administration for Content Managers and
    Contributors.

    Workflow invariant: `status` is NEVER edited by hand — drafts move
    through `submit_for_review` and the two `record_review` gates via
    the actions below, so the audit log always matches the state.
    Contributors (is_staff, Contributor group) only ever see and edit
    their own drafts; Content Managers/Admins see everything.
    """

    list_display = [
        "short_text",
        "question_type",
        "chapter",
        "subject",
        "difficulty",
        "marks",
        "status",
        "author",
        "created_at",
    ]
    list_filter = ["status", "question_type", "difficulty", "chapter"]
    search_fields = ["text", "explanation"]
    inlines = [AnswerOptionInline, QuestionReviewInline]
    readonly_fields = [
        "status",
        "created_by",
        "created_at",
        "updated_at",
        "difficulty_score",
        "supersedes",
    ]
    list_select_related = ("chapter", "chapter__subject", "created_by")
    actions = ["submit_for_review", "approve_gate", "reject_gate"]

    @admin.display(description="Question", ordering="text")
    def short_text(self, obj):
        return obj.text[:80]

    @admin.display(description="Subject", ordering="chapter__subject__name")
    def subject(self, obj):
        return obj.chapter.subject.name

    @admin.display(description="Author", ordering="created_by__username")
    def author(self, obj):
        return obj.created_by or "—"

    # -- Scoping ---------------------------------------------------

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if is_privileged(request.user):
            return qs
        # Contributors only ever see their own questions.
        return qs.filter(created_by=request.user)

    def has_view_permission(self, request, obj=None):
        if is_privileged(request.user):
            return super().has_view_permission(request, obj)
        if obj is None:
            return request.user.has_perm("questions.view_question")
        return obj.created_by_id == request.user.id

    def has_change_permission(self, request, obj=None):
        if is_privileged(request.user):
            return super().has_change_permission(request, obj)
        if obj is None:
            return request.user.has_perm("questions.change_question")
        # Drafts are editable by the author; once submitted the author
        # can only watch the review — edits reopen via rejection.
        return (
            obj.created_by_id == request.user.id
            and obj.status == Question.Status.DRAFT
        )

    def has_delete_permission(self, request, obj=None):
        # Content Managers/Admins only — contributors keep no delete.
        return is_privileged(request.user) and super().has_delete_permission(
            request, obj
        )

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

    # -- Workflow actions -------------------------------------------

    @admin.action(
        description="Submit selected drafts for review",
        permissions=["change"],
    )
    def submit_for_review(self, request, queryset):
        moved = skipped = 0
        for question in queryset:
            if not is_privileged(request.user) and (
                question.created_by_id != request.user.id
            ):
                skipped += 1
                continue
            try:
                question.submit_for_review()
                moved += 1
            except ValidationError:
                skipped += 1
        self.message_user(
            request,
            f"{moved} draft(s) submitted for review"
            + (f"; {skipped} skipped (not drafts or not yours)." if skipped else "."),
            messages.SUCCESS if moved else messages.WARNING,
        )

    @admin.action(
        description="Approve selected questions (publish)",
        permissions=["change"],
    )
    def approve_gate(self, request, queryset):
        if not is_privileged(request.user):
            self.message_user(
                request,
                "Only Content Managers can record review decisions.",
                messages.ERROR,
            )
            return
        moved = skipped = 0
        for question in queryset:
            try:
                question.record_review(
                    reviewer=request.user,
                    decision=QuestionReview.Decision.APPROVED,
                )
                moved += 1
            except ValidationError as exc:
                skipped += 1
                self.message_user(
                    request,
                    f"Q#{question.pk}: {exc.messages}",
                    messages.WARNING,
                )
        self.message_user(
            request,
            f"{moved} question(s) published"
            + (f"; {skipped} skipped." if skipped else "."),
            messages.SUCCESS if moved else messages.WARNING,
        )

    @admin.action(
        description="Reject selected questions (comment required)",
        permissions=["change"],
    )
    def reject_gate(self, request, queryset):
        if not is_privileged(request.user):
            self.message_user(
                request,
                "Only Content Managers can record review decisions.",
                messages.ERROR,
            )
            return
        # Second pass (confirmation page posted back) — a comment is
        # mandatory for rejections.
        if request.POST.get("post"):
            comment = request.POST.get("reject_comment", "").strip()
            if not comment:
                self.message_user(
                    request,
                    "A comment is required when rejecting.",
                    messages.ERROR,
                )
                return
            moved = skipped = 0
            for question in queryset:
                try:
                    question.record_review(
                        reviewer=request.user,
                        decision=QuestionReview.Decision.REJECTED,
                        comment=comment,
                    )
                    moved += 1
                except ValidationError as exc:
                    skipped += 1
                    self.message_user(
                        request,
                        f"Q#{question.pk}: {exc.messages}",
                        messages.WARNING,
                    )
            self.message_user(
                request,
                f"{moved} question(s) rejected back to draft"
                + (f"; {skipped} skipped." if skipped else "."),
                messages.SUCCESS if moved else messages.WARNING,
            )
            return None
        # First pass — render the confirmation page asking for the
        # required rejection comment.
        return render(
            request,
            "admin/questions/question/reject_confirmation.html",
            context={
                "questions": queryset,
                "action_name": "reject_gate",
            },
        )


@admin.register(QuestionStem)
class QuestionStemAdmin(admin.ModelAdmin):
    list_display = ["title", "created_by", "created_at"]
    search_fields = ["title", "content"]
    list_select_related = ("created_by",)


@admin.register(QuestionReview)
class QuestionReviewAdmin(admin.ModelAdmin):
    """Audit log — read-only by design; rows are created only by
    `Question.record_review`."""

    list_display = ["question", "step", "reviewer", "decision", "created_at"]
    list_filter = ["step", "decision"]
    search_fields = ["question__text", "comment"]
    list_select_related = ("question", "reviewer")
    readonly_fields = ["question", "step", "reviewer", "decision", "comment"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
