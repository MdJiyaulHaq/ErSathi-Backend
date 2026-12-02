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
    # Scope — exactly one is set. Syllabi are program documents; every
    # other type is curriculum content attached to a chapter (or to a
    # subject when it isn't chapter-specific, e.g. formula sheets).
    # Subject-scoped materials share across all programs that
    # cross-list the subject (Subject.programs is M2M).
    chapter = models.ForeignKey(
        Chapter,
        on_delete=models.CASCADE,
        related_name="materials",
        null=True,
        blank=True,
    )
    subject = models.ForeignKey(
        "taxonomy.Subject",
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

    class Meta:
        verbose_name = "study material"
        verbose_name_plural = "study materials"
        constraints = [
            # clean() mirrors these rules for form errors — the CHECKs
            # are what actually keep bad rows out of the database.
            models.CheckConstraint(
                condition=(
                    models.Q(
                        material_type="SYLLABUS",
                        program__isnull=False,
                        chapter__isnull=True,
                        subject__isnull=True,
                    )
                    | (
                        ~models.Q(material_type="SYLLABUS")
                        & models.Q(program__isnull=True)
                        & (
                            models.Q(chapter__isnull=False, subject__isnull=True)
                            | models.Q(chapter__isnull=True, subject__isnull=False)
                        )
                    )
                ),
                name="studymaterial_exactly_one_scope",
            ),
            models.CheckConstraint(
                condition=~models.Q(file="", external_url=""),
                name="studymaterial_has_source",
            ),
        ]

    def clean(self):
        errors = {}
        scope_count = sum(
            x is not None for x in (self.chapter_id, self.subject_id, self.program_id)
        )
        if scope_count != 1:
            errors["chapter"] = (
                "Attach exactly one scope: chapter, subject, or program."
            )
        if self.material_type == self.MaterialType.SYLLABUS:
            if self.program_id is None:
                errors["program"] = "Syllabus materials must attach to a program."
        elif self.program_id is not None:
            errors["program"] = "Only syllabus materials attach to a program."
        if not self.file and not self.external_url:
            errors["file"] = "Provide a file or an external URL."
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"{self.title} ({self.get_material_type_display()})"
