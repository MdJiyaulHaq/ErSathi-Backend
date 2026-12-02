from django import forms
from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.core.exceptions import ValidationError
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.html import format_html
from unfold.admin import ModelAdmin
from unfold.decorators import action, display

from core.admin_helpers import action_chip, back_to_referer, modal_attrs, status_badge
from core.permissions import is_admin

from .models import Notification, RoleApplication, StudentProfile, User


class RoleApplicationAdminForm(forms.ModelForm):
    """Runs the same eligibility checks apply() enforces — so an
    ineligible on-behalf creation (staff user, already a contributor,
    non-contributor → CM, duplicate pending) surfaces as a form error
    rather than a 500 inside save_model."""

    class Meta:
        model = RoleApplication
        fields = ("user", "target_role", "motivation")

    def clean(self):
        cleaned = super().clean()
        if not self.errors and self.instance.pk is None:
            try:
                RoleApplication.check_eligible(cleaned["user"], cleaned["target_role"])
            except ValidationError as exc:
                self.add_error(
                    "target_role",
                    getattr(exc, "message_dict", exc.messages),
                )
        return cleaned


# Define custom UserAdmin
class UserAdmin(BaseUserAdmin):
    list_display = (
        "id",
        "email",
        "username",
        "first_name",
        "last_name",
        "is_staff",
        "is_active",
        "date_joined",
    )
    list_filter = BaseUserAdmin.list_filter + (
        "is_staff",
        "is_active",
        "date_joined",
    )
    search_fields = ("email", "username", "first_name", "last_name")
    list_editable = ("is_staff", "is_active")
    ordering = ("first_name", "last_name")
    readonly_fields = ["is_active", "date_joined", "last_login"]

    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "email",
                    "username",
                    "password1",
                    "password2",
                    "first_name",
                    "last_name",
                ),
            },
        ),
    )

    def save_model(self, request, obj, form, change):
        """Ensure email is required before saving the model."""
        if not obj.email:
            raise ValueError("Email is required.")
        super().save_model(request, obj, form, change)


admin.site.register(User, UserAdmin)


# Define StudentProfileAdmin
@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "get_user_email",
        "user__first_name",
        "user__last_name",
        "bio",
        "program",
        "phone",
        "registration_date",
        "last_active",
    )
    list_filter = ("program", "registration_date", "last_active")
    search_fields = (
        "user__email",
        "user__username",
        "user__first_name",
        "user__last_name",
        "phone",
    )
    list_editable = ("phone", "program")
    list_select_related = ("user",)
    ordering = ("user__first_name", "user__last_name")
    raw_id_fields = ("user",)

    fields = (
        "user",
        "program",
        "phone",
        "bio",
        "registration_date",
        "last_active",
    )
    readonly_fields = ("registration_date", "last_active")

    @admin.display(description="User Email")
    def get_user_email(self, obj):
        return obj.user.email


# Define NotificationAdmin
@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("user", "type", "message_snippet", "is_read", "created_at", "link")
    list_filter = ("type", "is_read", "created_at", "user")
    search_fields = ("user__email", "user__username", "message")
    list_editable = ("is_read",)
    readonly_fields = ("created_at", "read_at", "link")
    raw_id_fields = ("user",)  # Useful for selecting the user

    @admin.display(description="Message Snippet")
    def message_snippet(self, obj):
        return obj.message[:50] + "..." if len(obj.message) > 50 else obj.message


# Register the User model with the custom UserAdmin

# StudentProfile and Notification are registered via @admin.register above


@admin.register(RoleApplication)
class RoleApplicationAdmin(ModelAdmin):
    """Staff decision surface for role requests.

    Status is read-only on the form — all transitions go through the
    batch actions so ``RoleApplication.decide()`` stays the single
    source of truth for group grants/revocations and the user
    notification. Admins may also create an application for a user
    directly (the 'make them X' path) — creation routes through
    ``RoleApplication.apply()`` so the instant contributor grant
    fires identically to the API.
    """

    form = RoleApplicationAdminForm
    list_display = (
        "user",
        "target_role",
        "status_badge_col",
        "decided_by",
        "created_at",
        "row_actions",
    )
    list_filter = ("status", "target_role", "created_at")
    search_fields = ("user__username", "user__email", "motivation")
    list_select_related = ("user", "decided_by")
    readonly_fields = (
        "status",
        "decided_by",
        "decided_at",
        "created_at",
        "updated_at",
    )
    raw_id_fields = ("user",)
    # Queue semantics — oldest application waits longest, serves first.
    ordering = ("created_at",)
    actions = ["approve_applications", "reject_applications"]
    actions_detail = ["approve_detail", "reject_detail"]

    class Media:
        js = ("admin/js/action-modal.js",)

    @display(
        description="Status",
        ordering="status",
        label={
            "Pending": "warning",
            "Approved": "success",
            "Rejected": "danger",
        },
    )
    def status_badge_col(self, obj):
        """Yellow pending, green approved, red rejected — same palette
        as the question workflow statuses."""
        return obj.get_status_display()

    @admin.display(description="Actions")
    def row_actions(self, obj):
        """State-aware action chips — pending rows get Approve and
        Reject; decided rows show the outcome pill."""
        if obj.status != RoleApplication.Status.PENDING:
            return status_badge(
                obj.get_status_display(),
                (
                    "success"
                    if obj.status == RoleApplication.Status.APPROVED
                    else "danger"
                ),
            )
        return format_html(
            "{}{}",
            action_chip(
                reverse(
                    "admin:core_roleapplication_approve_detail",
                    args=[obj.pk],
                ),
                "Approve",
                "primary",
                modal_attrs(
                    "Approve application",
                    "Approve",
                    "Grant this role? The applicant is notified.",
                ),
            ),
            action_chip(
                reverse(
                    "admin:core_roleapplication_reject_detail",
                    args=[obj.pk],
                ),
                "Reject",
                "danger",
                modal_attrs(
                    "Reject application",
                    "Reject",
                    "The applicant sees your reason.",
                    field="decision_note",
                ),
                gap=False,
            ),
        )

    def save_model(self, request, obj, form, change):
        if not change:
            app = RoleApplication.apply(
                user=obj.user,
                target_role=obj.target_role,
                motivation=obj.motivation,
            )
            # Point the admin's post-save redirect at the real row —
            # apply() created a separate instance.
            obj.pk = app.pk
            return
        super().save_model(request, obj, form, change)

    @admin.action(
        description="Approve selected applications",
        permissions=["change"],
    )
    def approve_applications(self, request, queryset):
        if not is_admin(request.user):
            self.message_user(
                request,
                "Only Administrators can decide role applications.",
                messages.ERROR,
            )
            return
        moved = skipped = 0
        for app in queryset:
            try:
                app.decide(request.user, approve=True)
                moved += 1
            except ValidationError:
                skipped += 1
        self.message_user(
            request,
            f"{moved} application(s) approved"
            + (f"; {skipped} skipped (already decided)." if skipped else "."),
            messages.SUCCESS if moved else messages.WARNING,
        )

    @admin.action(
        description="Reject selected applications",
        permissions=["change"],
    )
    def reject_applications(self, request, queryset):
        if not is_admin(request.user):
            self.message_user(
                request,
                "Only Administrators can decide role applications.",
                messages.ERROR,
            )
            return
        if "post" not in request.POST:
            # Intermediate page — collect the required reason.
            return render(
                request,
                "admin/core/roleapplication/reject_confirmation.html",
                {
                    "title": "Reject applications",
                    "applications": queryset,
                    "action_name": "reject_applications",
                },
            )
        note = request.POST.get("decision_note", "").strip()
        if not note:
            self.message_user(
                request,
                "A rejection reason is required.",
                messages.ERROR,
            )
            return
        moved = skipped = 0
        for app in queryset:
            try:
                app.decide(request.user, approve=False, note=note)
                moved += 1
            except ValidationError:
                skipped += 1
        self.message_user(
            request,
            f"{moved} application(s) rejected"
            + (f"; {skipped} skipped (already decided)." if skipped else "."),
            messages.SUCCESS if moved else messages.WARNING,
        )

    # -- Row/detail actions -----------------------------------------

    def _back(self, request, object_id):
        return back_to_referer(request, "admin:core_roleapplication_change", object_id)

    def _guard(self, request, obj):
        """Shared gate for both detail actions — privileged staff only,
        pending applications only. Returns True when the action may run."""
        if not is_admin(request.user):
            self.message_user(
                request,
                "Only Administrators can decide role applications.",
                messages.ERROR,
            )
            return False
        if obj.status != RoleApplication.Status.PENDING:
            self.message_user(
                request,
                "This application has already been decided.",
                messages.WARNING,
            )
            return False
        return True

    @action(
        description="Approve",
        url_path="approve",
        attrs={
            "data-modal": "",
            "data-title": "Approve application",
            "data-confirm": "Approve",
            "data-message": "Grant this role? The applicant is notified.",
        },
    )
    def approve_detail(self, request, object_id):
        app = self.get_object(request, object_id)
        if not self._guard(request, app):
            return self._back(request, object_id)
        try:
            app.decide(request.user, approve=True)
            self.message_user(request, "Application approved.", messages.SUCCESS)
        except ValidationError as exc:
            self.message_user(request, "; ".join(exc.messages), messages.WARNING)
        return self._back(request, object_id)

    @action(
        description="Reject",
        url_path="reject",
        attrs={
            "data-modal": "",
            "data-field": "decision_note",
            "data-title": "Reject application",
            "data-confirm": "Reject",
        },
    )
    def reject_detail(self, request, object_id):
        app = self.get_object(request, object_id)
        if not self._guard(request, app):
            return self._back(request, object_id)
        if request.method == "POST":
            note = request.POST.get("decision_note", "").strip()
            if not note:
                self.message_user(
                    request,
                    "A rejection reason is required.",
                    messages.ERROR,
                )
                return redirect(request.path)
            try:
                app.decide(request.user, approve=False, note=note)
                self.message_user(request, "Application rejected.", messages.SUCCESS)
            except ValidationError as exc:
                self.message_user(request, "; ".join(exc.messages), messages.WARNING)
            return self._back(request, object_id)
        # GET — standalone reason form (no-JS fallback)
        return render(
            request,
            "admin/core/roleapplication/reject_confirmation.html",
            {
                "title": "Reject application",
                "applications": [app],
                "action_name": "reject_detail",
            },
        )
