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


class BookmarkedItemSerializer(serializers.ModelSerializer):
    target_model = serializers.CharField(
        source="content_type.model", read_only=True
    )
    target_label = serializers.SerializerMethodField()

    class Meta:
        model = BookmarkedItem
        fields = [
            "id",
            "user",
            "content_type",
            "object_id",
            "target_model",
            "target_label",
            "created_at",
        ]
        read_only_fields = ["user", "created_at"]

    def get_target_label(self, obj):
        return (
            str(obj.content_object)
            if obj.content_object
            else f"#{obj.object_id}"
        )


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
