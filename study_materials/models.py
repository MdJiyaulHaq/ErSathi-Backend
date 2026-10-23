from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models

from taxonomy.models import Chapter


class StudyMaterial(models.Model):
    class MaterialType(models.TextChoices):
        NOTE = "NOTE", "Note"
        SYLLABUS = "SYLLABUS", "Syllabus"
        VIDEO = "VIDEO", "Video"
        PAST_PAPER = "PAST_PAPER", "Past Paper"
        PRACTICE_SET = "PRACTICE_SET", "Practice Set"

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    material_type = models.CharField(
        max_length=20,
        choices=MaterialType.choices,
        default=MaterialType.NOTE,
    )
    # Chapter-scoped (notes, practice sets) OR program-scoped (stream
    # syllabus) — exactly one should be set.
    chapter = models.ForeignKey(
        Chapter,
        on_delete=models.CASCADE,
        related_name="materials",
        null=True,
        blank=True,
    )
    program = models.ForeignKey(
        "taxonomy.Program",
        on_delete=models.CASCADE,
        related_name="materials",
        null=True,
        blank=True,
    )
    # Hosted file OR external link (video embed, drive doc, …).
    file = models.FileField(
        blank=True,
        upload_to="study_materials/",
        validators=[
            FileExtensionValidator(
                allowed_extensions=[
                    "pdf",
                    "doc",
                    "docx",
                    "odf",
                    "odt",
                    "txt",
                    "jpg",
                    "jpeg",
                    "png",
                    "svg",
                    "ppt",
                    "pptx",
                    "xls",
                    "xlsx",
                    "csv",
                    "mp4",
                    "mov",
                    "webm",
                    "mp3",
                    "wav",
                ]
            )
        ],
    )
    external_url = models.URLField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="uploaded_materials",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=True)

    def clean(self):
        errors = {}
        if (self.chapter is None) == (self.program is None):
            errors["chapter"] = "Attach exactly one of chapter or program."
        if not self.file and not self.external_url:
            errors["file"] = "Provide a file or an external URL."
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"{self.title} ({self.get_material_type_display()})"
