import os

from rest_framework import serializers

from study_materials.models import StudyMaterial


class StudyMaterialSerializer(serializers.ModelSerializer):
    # Read-side conveniences so clients can badge files and resolve the
    # scope label (chapter or program) without extra lookups.
    file_name = serializers.SerializerMethodField()
    extension = serializers.SerializerMethodField()
    chapter_title = serializers.SerializerMethodField()
    program_title = serializers.SerializerMethodField()

    class Meta:
        model = StudyMaterial
        fields = [
            "id",
            "title",
            "description",
            "material_type",
            "chapter",
            "chapter_title",
            "program",
            "program_title",
            "file",
            "file_name",
            "extension",
            "external_url",
            "is_active",
        ]
        read_only_fields = ["created_at", "updated_at"]
        extra_kwargs = {
            "title": {"required": True},
            "material_type": {"required": True},
            "chapter": {"required": False, "allow_null": True},
            "program": {"required": False, "allow_null": True},
            "file": {"required": False, "allow_null": True},
            "is_active": {"required": False},
        }

    def get_file_name(self, obj):
        return os.path.basename(obj.file.name) if obj.file else None

    def get_extension(self, obj):
        if not obj.file:
            return None
        ext = os.path.splitext(obj.file.name)[1].lstrip(".")
        return ext.lower() or None

    def get_chapter_title(self, obj):
        return obj.chapter.title if obj.chapter_id else None

    def get_program_title(self, obj):
        return obj.program.name if obj.program_id else None

    def validate(self, attrs):
        # Mirror the model invariants so API writes get the same errors
        # the admin's full_clean would produce.
        file_val = attrs.get("file") or (
            self.instance.file if self.instance else None
        )
        url_val = (
            attrs.get(
                "external_url", getattr(self.instance, "external_url", "")
            )
            or ""
        )
        chapter = attrs.get(
            "chapter", getattr(self.instance, "chapter", None)
        )
        program = attrs.get(
            "program", getattr(self.instance, "program", None)
        )
        if (chapter is None) == (program is None):
            raise serializers.ValidationError(
                {"chapter": "Attach exactly one of chapter or program."}
            )
        if not file_val and not url_val:
            raise serializers.ValidationError(
                {"file": "Provide a file or an external URL."}
            )
        return attrs
