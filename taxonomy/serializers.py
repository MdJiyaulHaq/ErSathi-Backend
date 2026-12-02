from rest_framework import serializers

from taxonomy.models import Chapter, Field, Program, Subject, Topic


class FieldSerializer(serializers.ModelSerializer):
    class Meta:
        model = Field
        fields = ["id", "name", "slug", "description", "created_at", "updated_at"]
        read_only_fields = ["slug", "created_at", "updated_at"]


class ProgramSerializer(serializers.ModelSerializer):
    field_name = serializers.CharField(source="field.name", read_only=True)

    class Meta:
        model = Program
        fields = [
            "id",
            "field",
            "field_name",
            "name",
            "code",
            "slug",
            "description",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["slug", "created_at", "updated_at"]


class SubjectSerializer(serializers.ModelSerializer):
    programs = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Program.objects.all()
    )

    class Meta:
        model = Subject
        fields = [
            "id",
            "name",
            "slug",
            "code",
            "programs",
            "is_core",
            "description",
            "prerequisites",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["slug", "created_at", "updated_at"]


class TopicSerializer(serializers.ModelSerializer):
    class Meta:
        model = Topic
        fields = [
            "id",
            "chapter",
            "name",
            "slug",
            "order",
            "description",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["chapter", "slug", "created_at", "updated_at"]

    def create(self, validated_data):
        chapter_id = self.context.get("chapter_id")
        if chapter_id is None:
            raise serializers.ValidationError(
                {
                    "chapter": (
                        "Topics must be created under a chapter "
                        "(/api/v1/subjects/<sid>/chapters/<cid>/topics/)."
                    )
                }
            )
        return Topic.objects.create(chapter_id=chapter_id, **validated_data)


class ChapterSerializer(serializers.ModelSerializer):
    topics = TopicSerializer(many=True, read_only=True)

    class Meta:
        model = Chapter
        fields = [
            "id",
            "subject",
            "title",
            "slug",
            "chapter_number",
            "content",
            "video_url",
            "learning_objectives",
            "estimated_duration_hours",
            "topics",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["subject", "slug", "created_at", "updated_at"]

    def create(self, validated_data):
        subject_id = self.context.get("subject_id")
        if subject_id is None:
            raise serializers.ValidationError(
                {
                    "subject": (
                        "Chapters must be created under a subject "
                        "(/api/v1/subjects/<id>/chapters/)."
                    )
                }
            )
        return Chapter.objects.create(subject_id=subject_id, **validated_data)
