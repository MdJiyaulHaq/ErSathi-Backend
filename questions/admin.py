from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.forms.models import BaseInlineFormSet
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.html import format_html
from unfold.admin import ModelAdmin, TabularInline
from unfold.decorators import action, display

from core.admin_helpers import action_chip, back_to_referer, modal_attrs, status_badge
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


class AnswerOptionInline(TabularInline):
    model = AnswerOption
    extra = 4
    formset = AnswerOptionInlineFormSet


class QuestionReviewInline(TabularInline):
    model = QuestionReview
    extra = 0
    can_delete = False
    readonly_fields = ["step", "reviewer", "decision_badge", "comment", "created_at"]
    fields = ["step", "reviewer", "decision_badge", "comment", "created_at"]

    def has_add_permission(self, request, obj=None):
        return False  # reviews are recorded via the workflow only

    @admin.display(description="Decision")
    def decision_badge(self, obj):
        if obj is None or not obj.decision:
            return "—"
        return status_badge(
            obj.get_decision_display(),
            "success" if obj.decision == QuestionReview.Decision.APPROVED else "danger",
        )


@admin.register(Question)
class QuestionAdmin(ModelAdmin):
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
        "status_badge_col",
        "author",
        "created_at",
        "row_actions",
    ]
    # Review queue semantics — oldest drafts wait longest, serve first.
    ordering = ("created_at",)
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
    # Unfold detail actions — same workflow gates as the list actions,
    # reachable from the question form itself. Guarded inside the
    # handlers: unfold passes object_id (not obj) to permission hooks,
    # and our has_*_permission signatures take the model instance.
    actions_detail = [
        "submit_for_review_detail",
        "approve_detail",
        "reject_detail",
    ]

    class Media:
        js = ("admin/js/action-modal.js",)

    @admin.display(description="Actions")
    def row_actions(self, obj):
        """State-aware action chips — reviewers get the workflow gates;
        authors see where their question sits in the pipeline instead."""
        request = getattr(self, "_request", None)
        is_reviewer = request is not None and is_privileged(request.user)
        if obj.status == Question.Status.DRAFT:
            return action_chip(
                reverse(
                    "admin:questions_question_submit_for_review_detail",
                    args=[obj.pk],
                ),
                "Submit",
                "outline",
                modal_attrs(
                    "Submit for review",
                    "Submit",
                    "Send this question for review?",
                ),
                gap=False,
            )
        if obj.status == Question.Status.IN_REVIEW:
            if not is_reviewer:
                return status_badge("Pending approval", "warning")
            return format_html(
                "{}{}",
                action_chip(
                    reverse(
                        "admin:questions_question_approve_detail",
                        args=[obj.pk],
                    ),
                    "Approve",
                    "primary",
                    modal_attrs(
                        "Approve question",
                        "Approve",
                        "Publish this question?",
                    ),
                ),
                action_chip(
                    reverse(
                        "admin:questions_question_reject_detail",
                        args=[obj.pk],
                    ),
                    "Reject",
                    "danger",
                    modal_attrs(
                        "Reject question",
                        "Reject",
                        "The author sees your reason.",
                        field="reject_comment",
                    ),
                    gap=False,
                ),
            )
        if obj.status == Question.Status.PUBLISHED and not is_reviewer:
            return status_badge("Approved", "success")
        return "—"

    @display(
        description="Status",
        ordering="status",
        label={
            "Draft": "default",
            "In review": "warning",
            "Published": "success",
            "Retired": "danger",
        },
    )
    def status_badge_col(self, obj):
        """Colored status pill — yellow in review, green published,
        red retired. Same palette every status surface uses."""
        return obj.get_status_display()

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
        # Display columns only receive the row — row_actions needs the
        # viewer to decide between workflow chips and status text.
        self._request = request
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
            obj.created_by_id == request.user.id and obj.status == Question.Status.DRAFT
        )

    def has_delete_permission(self, request, obj=None):
        # Content Managers/Admins only — contributors keep no delete.
        return is_privileged(request.user) and super().has_delete_permission(
            request, obj
        )

    def has_review_permission(self, request, obj=None):
        """Review gates (approve/reject) belong to Content Managers and
        Admins only — contributors author, they never decide."""
        return is_privileged(request.user)

    def get_form(self, request, obj=None, **kwargs):
        # Bind the request user so the daily contribution cap surfaces as
        # a form error — a raise in save_model would 500 instead.
        form_class = super().get_form(request, obj, **kwargs)
        if obj is not None:
            return form_class
        request_user = request.user

        class _RequestBoundForm(form_class):
            def clean(self):
                from core.contribution_limits import enforce_contribution_cap

                cleaned = super().clean()
                try:
                    get_user_model().objects.select_for_update().get(pk=request_user.pk)
                    enforce_contribution_cap(request_user)
                except ValidationError as exc:
                    self.add_error(None, exc.messages)
                return cleaned

        return _RequestBoundForm

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

    # -- Detail actions (question form) -----------------------------

    def _back_to_change(self, object_id):
        return redirect(reverse("admin:questions_question_change", args=[object_id]))

    def _back(self, request, object_id):
        """Return to wherever the action was triggered — changelist row
        actions go back to the (filtered) list, detail actions back to
        the form."""
        return back_to_referer(request, "admin:questions_question_change", object_id)

    @action(
        description="Submit for review",
        url_path="submit-for-review",
        attrs={
            "data-modal": "",
            "data-title": "Submit for review",
            "data-confirm": "Submit",
            "data-message": "Send this question for review?",
        },
    )
    def submit_for_review_detail(self, request, object_id):
        question = self.get_object(request, object_id)
        if not is_privileged(request.user) and (
            question.created_by_id != request.user.id
        ):
            self.message_user(
                request, "You can only submit your own drafts.", messages.ERROR
            )
            return self._back_to_change(object_id)
        try:
            question.submit_for_review()
            self.message_user(request, "Submitted for review.", messages.SUCCESS)
        except ValidationError as exc:
            self.message_user(request, "; ".join(exc.messages), messages.WARNING)
        return self._back(request, object_id)

    @action(
        description="Approve and publish",
        url_path="approve",
        permissions=["review"],
        attrs={
            "data-modal": "",
            "data-title": "Approve question",
            "data-confirm": "Approve",
            "data-message": "Publish this question?",
        },
    )
    def approve_detail(self, request, object_id):
        question = self.get_object(request, object_id)
        if not is_privileged(request.user):
            self.message_user(
                request,
                "Only Content Managers can record review decisions.",
                messages.ERROR,
            )
            return self._back_to_change(object_id)
        try:
            question.record_review(
                reviewer=request.user,
                decision=QuestionReview.Decision.APPROVED,
            )
            self.message_user(request, "Question published.", messages.SUCCESS)
        except ValidationError as exc:
            self.message_user(request, "; ".join(exc.messages), messages.WARNING)
        return self._back(request, object_id)

    @action(
        description="Reject back to draft",
        url_path="reject",
        permissions=["review"],
        attrs={
            "data-modal": "",
            "data-field": "reject_comment",
            "data-title": "Reject question",
            "data-confirm": "Reject",
        },
    )
    def reject_detail(self, request, object_id):
        question = self.get_object(request, object_id)
        if not is_privileged(request.user):
            self.message_user(
                request,
                "Only Content Managers can record review decisions.",
                messages.ERROR,
            )
            return self._back_to_change(object_id)
        if request.method == "POST":
            comment = request.POST.get("reject_comment", "").strip()
            if not comment:
                self.message_user(
                    request,
                    "A comment is required when rejecting.",
                    messages.ERROR,
                )
                return redirect(request.path)
            try:
                question.record_review(
                    reviewer=request.user,
                    decision=QuestionReview.Decision.REJECTED,
                    comment=comment,
                )
                self.message_user(request, "Rejected back to draft.", messages.SUCCESS)
            except ValidationError as exc:
                self.message_user(request, "; ".join(exc.messages), messages.WARNING)
            return self._back(request, object_id)
        # GET — same confirmation page the list action uses
        return render(
            request,
            "admin/questions/question/reject_confirmation.html",
            context={"questions": [question], "action_name": "reject_detail"},
        )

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
        permissions=["review"],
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
        permissions=["review"],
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

    list_display = [
        "question",
        "step",
        "reviewer",
        "decision_badge",
        "created_at",
    ]
    list_filter = ["step", "decision"]
    search_fields = ["question__text", "comment"]
    list_select_related = ("question", "reviewer")
    readonly_fields = [
        "question",
        "step",
        "reviewer",
        "decision_badge",
        "comment",
    ]

    def has_add_permission(self, request):
        return False

    @admin.display(description="Decision", ordering="decision")
    def decision_badge(self, obj):
        return status_badge(
            obj.get_decision_display(),
            "success" if obj.decision == QuestionReview.Decision.APPROVED else "danger",
        )

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
