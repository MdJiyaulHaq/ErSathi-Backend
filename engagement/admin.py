from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.shortcuts import redirect
from django.urls import NoReverseMatch, reverse
from django.utils.html import format_html
from unfold.admin import ModelAdmin
from unfold.decorators import action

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
    # No list_editable on status — inline edits bypass the transition
    # stamping (resolved_by/resolved_at). Use the row actions.
    readonly_fields = ["target", "created_at", "resolved_at"]
    actions_detail = [
        "mark_reviewed_detail",
        "resolve_detail",
        "dismiss_detail",
    ]

    class Media:
        js = ("admin/js/action-modal.js",)

    def _back(self, request):
        referer = request.META.get("HTTP_REFERER", "")
        if "/admin/" in referer:
            return redirect(referer)
        return redirect("admin:engagement_flaggeditem_changelist")

    def _transition(self, request, object_id, method, done_msg):
        obj = self.get_object(request, object_id)
        try:
            getattr(obj, method)(by=request.user)
            self.message_user(request, done_msg, messages.SUCCESS)
        except ValidationError as exc:
            self.message_user(request, "; ".join(exc.messages), messages.WARNING)
        return self._back(request)

    @action(description="Mark reviewed", url_path="mark-reviewed")
    def mark_reviewed_detail(self, request, object_id):
        return self._transition(
            request, object_id, "mark_reviewed", "Marked as reviewed."
        )

    @action(description="Resolve", url_path="resolve")
    def resolve_detail(self, request, object_id):
        return self._transition(request, object_id, "resolve", "Flag resolved.")

    @action(description="Dismiss", url_path="dismiss")
    def dismiss_detail(self, request, object_id):
        return self._transition(request, object_id, "dismiss", "Flag dismissed.")

    _CHIP = (
        '<a href="{url}" {attrs} class="inline-flex justify-center '
        'items-center px-2 py-1 rounded font-semibold {style} mr-1" '
        'style="min-width:80px;font-size:11px">{label}</a>'
    )

    @admin.display(description="Actions")
    def row_actions(self, obj):
        """State-aware triage actions — open flags offer all three,
        reviewed flags only the decisions, decided rows nothing."""
        chips = []
        base = "admin:engagement_flaggeditem_"
        if obj.status == FlaggedItem.Status.OPEN:
            chips.append(
                (
                    "mark_reviewed_detail",
                    "Review",
                    "border border-base-300 text-base-600 hover:bg-base-100",
                    'data-modal data-title="Mark reviewed" '
                    'data-confirm="Review" '
                    'data-message="Move this flag to reviewed?"',
                )
            )
        if obj.status in (
            FlaggedItem.Status.OPEN,
            FlaggedItem.Status.REVIEWED,
        ):
            chips += [
                (
                    "resolve_detail",
                    "Resolve",
                    "bg-primary-600 text-white hover:bg-primary-700",
                    'data-modal data-title="Resolve flag" '
                    'data-confirm="Resolve" '
                    'data-message="Mark this flag resolved?"',
                ),
                (
                    "dismiss_detail",
                    "Dismiss",
                    "border border-red-500 text-red-600 hover:bg-red-50",
                    'data-modal data-title="Dismiss flag" '
                    'data-confirm="Dismiss" '
                    'data-message="Dismiss this flag as not actionable?"',
                ),
            ]
        if not chips:
            return "—"
        return format_html(
            "".join(
                self._CHIP.format(
                    url=reverse(base + name, args=[obj.pk]),
                    style=style,
                    label=label,
                    attrs=attrs,
                )
                for name, label, style, attrs in chips
            )
        )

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

    def _toggle(self, request, object_id, deleted, msg):
        obj = self.get_object(request, object_id)
        obj.is_deleted = deleted
        obj.save(update_fields=["is_deleted", "updated_at"])
        self.message_user(request, msg, messages.SUCCESS)
        referer = request.META.get("HTTP_REFERER", "")
        return redirect(
            referer if "/admin/" in referer else "admin:engagement_comment_changelist"
        )

    @action(description="Hide (soft-delete)", url_path="hide")
    def hide_detail(self, request, object_id):
        return self._toggle(request, object_id, True, "Comment hidden.")

    @action(description="Restore", url_path="restore")
    def restore_detail(self, request, object_id):
        return self._toggle(request, object_id, False, "Comment restored.")

    @admin.display(description="Actions")
    def row_actions(self, obj):
        label = "Restore" if obj.is_deleted else "Hide"
        name = "restore_detail" if obj.is_deleted else "hide_detail"
        return format_html(
            '<a href="{}" data-modal data-title="{} comment" '
            'data-confirm="{}" data-message="This changes comment '
            'visibility for everyone." '
            'class="inline-flex justify-center items-center '
            "px-2 py-1 rounded font-semibold border "
            'border-base-300 text-base-600 hover:bg-base-100" '
            'style="min-width:80px;font-size:11px">{}</a>',
            reverse(f"admin:engagement_comment_{name}", args=[obj.pk]),
            label,
            label,
            label,
        )


@admin.register(UserNote)
class UserNoteAdmin(admin.ModelAdmin):
    list_display = ["user", "question", "topic", "updated_at"]
    list_filter = ["question", "topic"]
    search_fields = ["user__username", "body"]
    list_select_related = ("user", "question", "topic")
