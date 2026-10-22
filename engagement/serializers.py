from rest_framework import serializers

from engagement.models import LikedItem, Tag, UserNote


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
