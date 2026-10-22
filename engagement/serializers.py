from django.contrib.contenttypes.models import ContentType
from rest_framework import serializers

from engagement.models import (
    BookmarkedItem,
    Comment,
    FlaggedItem,
    LikedItem,
    Tag,
    UserNote,
)


class TagSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tag
        fields = ["id", "label", "slug", "created_at"]
        read_only_fields = ["id", "slug", "created_at"]


class LikedItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = LikedItem
        fields = ["id", "user", "content_type", "object_id", "created_at"]
        read_only_fields = ["user", "created_at"]


class UserNoteSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserNote
        fields = ["id", "user", "question", "topic", "body", "created_at", "updated_at"]
        read_only_fields = ["user", "created_at", "updated_at"]

    def validate(self, data):
        question = data.get("question", getattr(self.instance, "question", None))
        topic = data.get("topic", getattr(self.instance, "topic", None))
        if question and topic:
            raise serializers.ValidationError(
                "A note targets either a question or a topic, not both."
            )
        if not question and not topic:
            raise serializers.ValidationError(
                "A note needs a question or a topic."
            )
        return data


class FlaggedItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = FlaggedItem
        fields = [
            "id",
            "user",
            "content_type",
            "object_id",
            "reason",
            "detail",
            "status",
            "created_at",
            "resolved_at",
            "resolved_by",
        ]
        # Status workflow is staff-owned — flaggers only report.
        read_only_fields = [
            "user",
            "status",
            "created_at",
            "resolved_at",
            "resolved_by",
        ]


#: model name -> (app_label, model) for targets users may bookmark.
#: Whitelist — prevents pinning arbitrary internal models.
BOOKMARKABLE_MODELS = {
    "question": ("questions", "question"),
    "chapter": ("taxonomy", "chapter"),
    "studymaterial": ("study_materials", "studymaterial"),
}


class BookmarkedItemSerializer(serializers.ModelSerializer):
    target_model = serializers.CharField(
        source="content_type.model", read_only=True
    )
    target_label = serializers.SerializerMethodField()
    target_context = serializers.SerializerMethodField()
    # Write-only alias so clients send {'model': 'question', ...}
    # instead of knowing ContentType ids.
    model = serializers.CharField(
        write_only=True,
        required=False,
        help_text="Friendly target name, e.g. 'question'.",
    )

    class Meta:
        model = BookmarkedItem
        fields = [
            "id",
            "user",
            "model",
            "content_type",
            "object_id",
            "target_model",
            "target_label",
            "target_context",
            "created_at",
        ]
        read_only_fields = ["user", "created_at"]
        extra_kwargs = {"content_type": {"required": False}}

    def validate(self, attrs):
        name = attrs.pop("model", None)
        if name is not None:
            target = BOOKMARKABLE_MODELS.get(name)
            if target is None:
                raise serializers.ValidationError(
                    {"model": f"Unsupported bookmark target '{name}'."}
                )
            attrs["content_type"] = ContentType.objects.get(
                app_label=target[0], model=target[1]
            )
        elif self.instance is None and not attrs.get("content_type"):
            raise serializers.ValidationError(
                "model or content_type is required."
            )
        return attrs

    def get_target_label(self, obj):
        o = obj.content_object
        if o is None:
            return f"#{obj.object_id}"
        if obj.content_type.model == "question":
            # Question.__str__ prefixes "[type]" — the row wants the stem.
            return o.text
        return str(o)

    def get_target_context(self, obj):
        """Where the target belongs — e.g. 'Physics · Chapter 3'.
        None when there's nothing useful to show."""
        o = obj.content_object
        if o is None:
            return None
        model = obj.content_type.model
        if model == "question":
            chapter = getattr(o, "chapter", None)
            subject = getattr(chapter, "subject", None)
            if chapter and subject:
                return f"{subject.name} · Chapter {chapter.chapter_number}"
            if chapter:
                return f"Chapter {chapter.chapter_number}"
        if model == "chapter":
            subject = getattr(o, "subject", None)
            return subject.name if subject else None
        return None


class CommentSerializer(serializers.ModelSerializer):
    reply_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Comment
        fields = [
            "id",
            "user",
            "content_type",
            "object_id",
            "parent",
            "body",
            "reply_count",
            "is_deleted",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "user",
            "reply_count",
            "is_deleted",
            "created_at",
            "updated_at",
        ]

    def validate(self, data):
        parent = data.get("parent", getattr(self.instance, "parent", None))
        if parent is not None:
            ct = data.get("content_type", getattr(self.instance, "content_type", None))
            oid = data.get("object_id", getattr(self.instance, "object_id", None))
            same_target = (
                ct is not None
                and parent.content_type_id == ct.pk
                and oid == parent.object_id
            )
            if not same_target:
                raise serializers.ValidationError(
                    {"parent": "A reply must target the same object "
                               "as its parent comment."}
                )
            if parent.parent_id:
                raise serializers.ValidationError(
                    {"parent": "Replies can only nest one level deep."}
                )
        body = data.get("body", getattr(self.instance, "body", ""))
        if not body.strip():
            raise serializers.ValidationError({"body": "Comment cannot be empty."})
        return data
