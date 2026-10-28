"""DRF serializers for engagement models.

Target relationships are concrete FKs now (question/study_material/
comment) — no more content_type + object_id indirection. Reads expose
a ``target`` summary (model + label) so clients don't need to inspect
which FK is populated; writes set the FK directly.
"""

from rest_framework import serializers

from .models import BookmarkedItem, Comment, FlaggedItem, LikedItem, Tag, UserNote


def _target_name(obj):
    """Model name of whichever target FK is populated — mirrors the old
    content_type.model read so API consumers keep a stable field."""
    if getattr(obj, "question_id", None):
        return "question"
    if getattr(obj, "study_material_id", None):
        return "studymaterial"
    if getattr(obj, "comment_id", None):
        return "comment"
    if getattr(obj, "topic_id", None):
        return "topic"
    return None


def _target_label(obj):
    """Human label for the target — question stems, material titles."""
    target = obj.content_object
    if target is None:
        return None
    if getattr(obj, "question_id", None):
        return target.text  # Question.__str__ prefixes "[type]" — show the stem
    return str(target)


class TagSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tag
        fields = ["id", "label", "slug", "created_at"]
        read_only_fields = ["id", "slug", "created_at"]


class LikedItemSerializer(serializers.ModelSerializer):
    target_model = serializers.SerializerMethodField()
    target_label = serializers.SerializerMethodField()

    class Meta:
        model = LikedItem
        fields = [
            "id",
            "user",
            "question",
            "comment",
            "target_model",
            "target_label",
            "created_at",
        ]
        read_only_fields = ["user", "created_at"]

    def get_target_model(self, obj) -> str | None:
        return _target_name(obj)

    def get_target_label(self, obj) -> str | None:
        return _target_label(obj)

    def validate(self, attrs):
        question = attrs.get("question", getattr(self.instance, "question_id", None))
        comment = attrs.get("comment", getattr(self.instance, "comment_id", None))
        if bool(question) == bool(comment):
            raise serializers.ValidationError(
                "A like needs exactly one target (question or comment)."
            )
        return attrs


class FlaggedItemSerializer(serializers.ModelSerializer):
    target_model = serializers.SerializerMethodField()
    target_label = serializers.SerializerMethodField()
    open_flag_count = serializers.SerializerMethodField()

    class Meta:
        model = FlaggedItem
        fields = [
            "id",
            "user",
            "question",
            "comment",
            "target_model",
            "target_label",
            "reason",
            "detail",
            "status",
            "open_flag_count",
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

    def get_target_model(self, obj) -> str | None:
        return _target_name(obj)

    def get_target_label(self, obj) -> str | None:
        return _target_label(obj)

    def get_open_flag_count(self, obj) -> int | None:
        """How many OPEN reports this flag's target has — read from the
        viewset annotation; on POST responses the instance skips that
        queryset, so compute it directly there."""
        count = getattr(obj, "_open_flag_count", None)
        if count is not None or obj.pk is None:
            return count
        open_flags = FlaggedItem.objects.filter(status=FlaggedItem.Status.OPEN)
        if obj.question_id:
            return open_flags.filter(question_id=obj.question_id).count()
        if obj.comment_id:
            return open_flags.filter(comment_id=obj.comment_id).count()
        return None

    def validate(self, attrs):
        question = attrs.get("question", getattr(self.instance, "question_id", None))
        comment = attrs.get("comment", getattr(self.instance, "comment_id", None))
        if bool(question) == bool(comment):
            raise serializers.ValidationError(
                "A flag needs exactly one target (question or comment)."
            )
        return attrs


class BookmarkedItemSerializer(serializers.ModelSerializer):
    target_model = serializers.SerializerMethodField()
    target_label = serializers.SerializerMethodField()
    target_context = serializers.SerializerMethodField()

    class Meta:
        model = BookmarkedItem
        fields = [
            "id",
            "user",
            "question",
            "study_material",
            "target_model",
            "target_label",
            "target_context",
            "created_at",
        ]
        read_only_fields = ["user", "created_at"]

    def get_target_model(self, obj) -> str | None:
        return _target_name(obj)

    def get_target_label(self, obj) -> str | None:
        return _target_label(obj)

    def get_target_context(self, obj) -> str | None:
        """Where the target belongs — e.g. 'Physics · Chapter 3'.
        None when there's nothing useful to show."""
        q = obj.question
        if q is not None:
            chapter = getattr(q, "chapter", None)
            subject = getattr(chapter, "subject", None)
            if chapter and subject:
                return f"{subject.name} · Chapter {chapter.chapter_number}"
            if chapter:
                return f"Chapter {chapter.chapter_number}"
        return None

    def validate(self, attrs):
        question = attrs.get("question", getattr(self.instance, "question_id", None))
        material = attrs.get(
            "study_material", getattr(self.instance, "study_material_id", None)
        )
        if bool(question) == bool(material):
            raise serializers.ValidationError(
                "A bookmark needs exactly one target (question or material)."
            )
        return attrs


class CommentSerializer(serializers.ModelSerializer):
    reply_count = serializers.IntegerField(read_only=True)
    target_model = serializers.SerializerMethodField()

    class Meta:
        model = Comment
        fields = [
            "id",
            "user",
            "question",
            "study_material",
            "target_model",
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

    def get_target_model(self, obj) -> str | None:
        return _target_name(obj)

    def validate(self, data):
        question = data.get("question", getattr(self.instance, "question_id", None))
        material = data.get(
            "study_material", getattr(self.instance, "study_material_id", None)
        )
        if bool(question) == bool(material):
            raise serializers.ValidationError(
                "A comment needs exactly one target (question or material)."
            )

        parent = data.get("parent", getattr(self.instance, "parent", None))
        if parent is not None:
            same_target = parent.question_id == getattr(
                question, "pk", question
            ) and parent.study_material_id == getattr(material, "pk", material)
            if not same_target:
                raise serializers.ValidationError(
                    {
                        "parent": "A reply must target the same object "
                        "as its parent comment."
                    }
                )
            if parent.parent_id:
                raise serializers.ValidationError(
                    {"parent": "Replies can only nest one level deep."}
                )
        body = data.get("body", getattr(self.instance, "body", ""))
        if not body.strip():
            raise serializers.ValidationError({"body": "Comment cannot be empty."})
        return data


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
            raise serializers.ValidationError("A note needs a question or a topic.")
        return data
