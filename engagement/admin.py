from django.contrib import admin

from .models import LikedItem, Tag, TaggedItem, UserNote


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


@admin.register(UserNote)
class UserNoteAdmin(admin.ModelAdmin):
    list_display = ["user", "question", "topic", "updated_at"]
    list_filter = ["question", "topic"]
    search_fields = ["user__username", "body"]
    list_select_related = ("user", "question", "topic")
