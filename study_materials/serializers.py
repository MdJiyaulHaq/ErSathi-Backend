import os

from rest_framework import serializers

from study_materials.models import StudyMaterial


class StudyMaterialSerializer(serializers.ModelSerializer):
    # Read-side conveniences so clients can badge files and resolve the
    # scope label (chapter or program) without extra lookups.
    file_name = serializers.SerializerMethodField()
    extension = serializers.SerializerMethodField()
    bookmark_id = serializers.SerializerMethodField()
    chapter_title = serializers.SerializerMethodField()
    subject_title = serializers.SerializerMethodField()
    program_title = serializers.SerializerMethodField()

    class Meta:
        model = StudyMaterial
        fields = [
            "id",
            "bookmark_id",
            "title",
            "description",
            "material_type",
            "chapter",
            "chapter_title",
            "subject",
            "subject_title",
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
            "subject": {"required": False, "allow_null": True},
            "program": {"required": False, "allow_null": True},
            "file": {"required": False, "allow_null": True},
            "is_active": {"required": False},
        }

    def get_file_name(self, obj) -> str | None:
        return os.path.basename(obj.file.name) if obj.file else None

    def get_extension(self, obj) -> str | None:
        if not obj.file:
            return None
        ext = os.path.splitext(obj.file.name)[1].lstrip(".")
        return ext.lower() or None

    def get_bookmark_id(self, obj) -> str | None:
        bookmark_id = getattr(obj, "bookmark_id", None)
        return str(bookmark_id) if bookmark_id else None

    def get_chapter_title(self, obj) -> str | None:
        return obj.chapter.title if obj.chapter_id else None

    def get_subject_title(self, obj) -> str | None:
        # Resolved label — chapter materials show their parent subject.
        if obj.subject_id:
            return obj.subject.name
        if obj.chapter_id:
            return obj.chapter.subject.name
        return None

    def get_program_title(self, obj) -> str | None:
        return obj.program.name if obj.program_id else None

    def validate(self, attrs):
        # Mirror the model's scope rules so API writes get the same
        # errors the admin's full_clean would produce.
        inst = self.instance
        chapter = attrs.get("chapter", getattr(inst, "chapter", None))
        subject = attrs.get("subject", getattr(inst, "subject", None))
        program = attrs.get("program", getattr(inst, "program", None))
        mtype = attrs.get("material_type", getattr(inst, "material_type", None))
        file_val = attrs.get("file") or (inst.file if inst else None)
        url_val = attrs.get("external_url", getattr(inst, "external_url", "")) or ""

        errors = {}
        if sum(x is not None for x in (chapter, subject, program)) != 1:
            errors["chapter"] = (
                "Attach exactly one scope: chapter, subject, or program."
            )
        if mtype == StudyMaterial.MaterialType.SYLLABUS:
            if program is None:
                errors["program"] = "Syllabus materials must attach to a program."
        elif program is not None:
            errors["program"] = "Only syllabus materials attach to a program."
        if not file_val and not url_val:
            errors["file"] = "Provide a file or an external URL."
        if errors:
            raise serializers.ValidationError(errors)
        return attrs
