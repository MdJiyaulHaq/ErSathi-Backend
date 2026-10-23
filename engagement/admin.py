from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.urls import NoReverseMatch, reverse
from django.utils.html import format_html
from unfold.admin import ModelAdmin
from unfold.decorators import action

from core.admin_helpers import (
    action_chip,
    back_to_referer,
    modal_attrs,
    require_admin,
    toggle_field,
)

from .models import (
    BookmarkedItem,
    Comment,
    FlaggedItem,
    LikedItem,
    Tag,
    TaggedItem,
    UserNote,
)


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    list_display = ["label", "slug", "created_at"]
    search_fields = ["label"]
    prepopulated_fields = {"slug": ("label",)}


@admin.register(TaggedItem)
class TaggedItemAdmin(admin.ModelAdmin):
    list_display = ["tag", "content_type", "object_id", "content_object"]
    list_filter = ["content_type"]
    search_fields = ["tag__label"]
    list_select_related = ("tag", "content_type")


@admin.register(LikedItem)
class LikedItemAdmin(admin.ModelAdmin):
    list_display = ["user", "content_type", "object_id", "created_at"]
    list_filter = ["content_type"]
    list_select_related = ("user", "content_type")


@admin.register(FlaggedItem)
class FlaggedItemAdmin(ModelAdmin):
    """Staff triage queue for content reports."""

    list_display = [
        "user",
        "target",
        "reason",
        "status",
        "created_at",
        "resolved_by",
        "row_actions",
    ]
    list_filter = ["status", "reason", "content_type", "created_at"]
    search_fields = ["user__username", "detail"]
    list_select_related = ("user", "content_type", "resolved_by")
    ordering = ("created_at",)
    # Status is transition-only everywhere — changelist chips and
    # detail buttons are the sole paths so resolved_by/resolved_at
    # stamping can never be bypassed.
    readonly_fields = ["status", "target", "created_at", "resolved_at"]
    actions_detail = [
        "mark_reviewed_detail",
        "resolve_detail",
        "dismiss_detail",
    ]

    class Media:
        js = ("admin/js/action-modal.js",)

    def _back(self, request):
        return back_to_referer(request, "admin:engagement_flaggeditem_changelist")

    def _transition(self, request, object_id, method, done_msg):
        # Admin-only — matches the view boundary: CMs can't even list
        # flags, so they must not mutate them via direct URLs.
        if not require_admin(self, request):
            return self._back(request)
        obj = self.get_object(request, object_id)
        try:
            getattr(obj, method)(by=request.user)
            self.message_user(request, done_msg, messages.SUCCESS)
        except ValidationError as exc:
            self.message_user(request, "; ".join(exc.messages), messages.WARNING)
        return self._back(request)

    @action(
        description="Mark reviewed",
        url_path="mark-reviewed",
        attrs={
            "data-modal": "",
            "data-title": "Mark reviewed",
            "data-confirm": "Review",
            "data-message": "Move this flag to reviewed?",
        },
    )
    def mark_reviewed_detail(self, request, object_id):
        return self._transition(
            request, object_id, "mark_reviewed", "Marked as reviewed."
        )

    @action(
        description="Resolve",
        url_path="resolve",
        attrs={
            "data-modal": "",
            "data-title": "Resolve flag",
            "data-confirm": "Resolve",
            "data-message": "Mark this flag resolved?",
        },
    )
    def resolve_detail(self, request, object_id):
        return self._transition(request, object_id, "resolve", "Flag resolved.")

    @action(
        description="Dismiss",
        url_path="dismiss",
        attrs={
            "data-modal": "",
            "data-title": "Dismiss flag",
            "data-confirm": "Dismiss",
            "data-message": "Dismiss this flag as not actionable?",
        },
    )
    def dismiss_detail(self, request, object_id):
        return self._transition(request, object_id, "dismiss", "Flag dismissed.")

    @admin.display(description="Actions")
    def row_actions(self, obj):
        """State-aware triage actions — open flags offer all three,
        reviewed flags only the decisions, decided rows nothing."""
        base = "admin:engagement_flaggeditem_"
        chips = []
        if obj.status == FlaggedItem.Status.OPEN:
            chips.append(
                action_chip(
                    reverse(base + "mark_reviewed_detail", args=[obj.pk]),
                    "Review",
                    "neutral",
                    modal_attrs(
                        "Mark reviewed",
                        "Review",
                        "Move this flag to reviewed?",
                    ),
                )
            )
        if obj.status in (
            FlaggedItem.Status.OPEN,
            FlaggedItem.Status.REVIEWED,
        ):
            chips += [
                action_chip(
                    reverse(base + "resolve_detail", args=[obj.pk]),
                    "Resolve",
                    "primary",
                    modal_attrs(
                        "Resolve flag",
                        "Resolve",
                        "Mark this flag resolved?",
                    ),
                ),
                action_chip(
                    reverse(base + "dismiss_detail", args=[obj.pk]),
                    "Dismiss",
                    "danger",
                    modal_attrs(
                        "Dismiss flag",
                        "Dismiss",
                        "Dismiss this flag as not actionable?",
                    ),
                    gap=False,
                ),
            ]
        if not chips:
            return "—"
        return format_html("{}" * len(chips), *chips)

    @admin.display(description="Flagged content", ordering="content_type")
    def target(self, obj):
        """One-click hop to the flagged object's change page."""
        target = obj.content_object
        if target is None:
            return f"{obj.content_type} #{obj.object_id} (deleted)"
        try:
            url = reverse(
                f"admin:{target._meta.app_label}_{target._meta.model_name}_change",
                args=[target.pk],
            )
        except NoReverseMatch:
            return str(target)
        return format_html('<a href="{}">{}</a>', url, target)


@admin.register(BookmarkedItem)
class BookmarkedItemAdmin(admin.ModelAdmin):
    list_display = ["user", "content_type", "object_id", "created_at"]
    list_filter = ["content_type", "created_at"]
    search_fields = ["user__username"]
    list_select_related = ("user", "content_type")


@admin.register(Comment)
class CommentAdmin(ModelAdmin):
    list_display = [
        "user",
        "content_type",
        "object_id",
        "parent",
        "is_deleted",
        "created_at",
        "row_actions",
    ]
    list_filter = ["is_deleted", "content_type", "created_at"]
    search_fields = ["user__username", "body"]
    list_select_related = ("user", "content_type", "parent")
    ordering = ("-created_at",)
    actions_detail = ["hide_detail", "restore_detail"]

    class Media:
        js = ("admin/js/action-modal.js",)

    @action(
        description="Hide (soft-delete)",
        url_path="hide",
        attrs={
            "data-modal": "",
            "data-title": "Hide comment",
            "data-confirm": "Hide",
            "data-message": "This changes comment visibility for everyone.",
        },
    )
    def hide_detail(self, request, object_id):
        return toggle_field(
            self,
            request,
            object_id,
            "is_deleted",
            True,
            "Comment hidden.",
            "admin:engagement_comment_changelist",
            admin_only=True,
        )

    @action(
        description="Restore",
        url_path="restore",
        attrs={
            "data-modal": "",
            "data-title": "Restore comment",
            "data-confirm": "Restore",
            "data-message": "This changes comment visibility for everyone.",
        },
    )
    def restore_detail(self, request, object_id):
        return toggle_field(
            self,
            request,
            object_id,
            "is_deleted",
            False,
            "Comment restored.",
            "admin:engagement_comment_changelist",
            admin_only=True,
        )

    @admin.display(description="Actions")
    def row_actions(self, obj):
        label = "Restore" if obj.is_deleted else "Hide"
        name = "restore_detail" if obj.is_deleted else "hide_detail"
        return action_chip(
            reverse(f"admin:engagement_comment_{name}", args=[obj.pk]),
            label,
            "neutral",
            modal_attrs(
                f"{label} comment",
                label,
                "This changes comment visibility for everyone.",
            ),
            gap=False,
        )


@admin.register(UserNote)
class UserNoteAdmin(admin.ModelAdmin):
    list_display = ["user", "question", "topic", "updated_at"]
    list_filter = ["question", "topic"]
    search_fields = ["user__username", "body"]
    list_select_related = ("user", "question", "topic")
