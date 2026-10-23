from django.contrib import admin
from django.urls import NoReverseMatch, reverse
from django.utils.html import format_html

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
class FlaggedItemAdmin(admin.ModelAdmin):
    """Staff triage queue for content reports."""

    list_display = [
        "user",
        "target",
        "reason",
        "status",
        "created_at",
        "resolved_by",
    ]
    list_filter = ["status", "reason", "content_type", "created_at"]
    search_fields = ["user__username", "detail"]
    list_select_related = ("user", "content_type", "resolved_by")
    list_editable = ["status"]
    readonly_fields = ["target", "created_at", "resolved_at"]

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
class CommentAdmin(admin.ModelAdmin):
    list_display = [
        "user",
        "content_type",
        "object_id",
        "parent",
        "is_deleted",
        "created_at",
    ]
    list_filter = ["is_deleted", "content_type", "created_at"]
    search_fields = ["user__username", "body"]
    list_select_related = ("user", "content_type", "parent")


@admin.register(UserNote)
class UserNoteAdmin(admin.ModelAdmin):
    list_display = ["user", "question", "topic", "updated_at"]
    list_filter = ["question", "topic"]
    search_fields = ["user__username", "body"]
    list_select_related = ("user", "question", "topic")
