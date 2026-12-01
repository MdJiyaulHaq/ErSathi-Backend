"""Domain-agnostic curriculum taxonomy.

Field → Program → Subject → Chapter → Topic

The tree is data, not code: adding "Medical" or any future field of study
means inserting rows, never editing Python. Everything downstream (question
bank, exams, mastery, spaced repetition) targets taxonomy leaves.
"""

from django.core.exceptions import ValidationError
from django.db import models
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _


class Field(models.Model):
    """Top level of study, e.g. "Engineering", "Medical"."""

    name = models.CharField(_("name"), max_length=100, unique=True)
    slug = models.SlugField(_("slug"), max_length=100, unique=True)
    description = models.TextField(_("description"), blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("field of study")
        verbose_name_plural = _("fields of study")
        ordering = ["name"]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Program(models.Model):
    """A degree program within a field, e.g. "Civil Engineering".

    Replaces the old hardcoded 14-entry Discipline enum — programs are rows,
    so Medical (MBBS, Nursing, ...) lands without code changes.
    """

    field = models.ForeignKey(
        Field,
        on_delete=models.PROTECT,
        related_name="programs",
        verbose_name=_("field of study"),
    )
    name = models.CharField(_("name"), max_length=150, unique=True)
    code = models.CharField(_("code"), max_length=10, unique=True)
    slug = models.SlugField(_("slug"), max_length=150, unique=True)
    description = models.TextField(_("description"), blank=True)
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("program")
        verbose_name_plural = _("programs")
        ordering = ["field__name", "name"]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Subject(models.Model):
    """A course, e.g. "Engineering Mathematics I".

    Cross-listed across programs via the programs M2M; a subject can serve
    Civil and Computer engineering alike, or span MBBS and Nursing.
    """

    name = models.CharField(_("name"), max_length=200, unique=True)
    slug = models.SlugField(_("slug"), unique=True, blank=True)
    code = models.CharField(_("code"), max_length=20, unique=True)
    programs = models.ManyToManyField(
        Program, related_name="subjects", verbose_name=_("programs"), blank=True
    )
    is_core = models.BooleanField(_("is core"), default=True)
    weight = models.PositiveSmallIntegerField(
        _("weight"),
        default=1,
        help_text=_(
            "Marks weightage of this subject — weighted practice draws "
            "sample proportionally to subject x chapter weights."
        ),
    )
    description = models.TextField(_("description"), null=True, blank=True)
    prerequisites = models.ManyToManyField(
        "self",
        symmetrical=False,
        related_name="required_for",
        blank=True,
        verbose_name=_("prerequisites"),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["code", "name"]
        verbose_name = _("subject")
        verbose_name_plural = _("subjects")

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def clean(self):
        super().clean()
        # Cycle guard: a subject must never (transitively) require itself.
        if self.pk:
            seen = set()
            stack = list(self.prerequisites.all())
            while stack:
                prereq = stack.pop()
                if prereq.pk == self.pk or prereq.pk in seen:
                    raise ValidationError(
                        {"prerequisites": _("Subject prerequisite cycle detected.")}
                    )
                seen.add(prereq.pk)
                stack.extend(prereq.prerequisites.all())

    def __str__(self):
        return f"{self.code} - {self.name}"


class Chapter(models.Model):
    """An ordered unit within a subject, e.g. "Chapter 3: Limits"."""

    subject = models.ForeignKey(
        Subject, on_delete=models.CASCADE, related_name="chapters"
    )
    title = models.CharField(_("title"), max_length=200)
    slug = models.SlugField(_("slug"), blank=True)
    chapter_number = models.PositiveIntegerField(
        _("chapter number"),
        help_text=_("Chapter order within its subject."),
    )
    content = models.TextField(_("content"))  # Rich text via CKEditor 5 in admin
    video_url = models.URLField(_("video URL"), blank=True)
    learning_objectives = models.TextField(
        _("learning objectives"), blank=True
    )  # Rich text via CKEditor 5 in admin
    estimated_duration_hours = models.PositiveIntegerField(
        _("estimated duration (hours)"),
        help_text=_("Estimated hours; use 0 when no estimate has been curated."),
    )
    weight = models.PositiveSmallIntegerField(
        _("weight"),
        default=1,
        help_text=_(
            "Marks weightage of this chapter within its subject — "
            "practice draws sample proportionally to it."
        ),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["subject", "chapter_number"]
        # Numbering is scoped per subject — chapter 1 exists in every subject.
        unique_together = [("subject", "chapter_number"), ("subject", "slug")]
        verbose_name = _("chapter")
        verbose_name_plural = _("chapters")

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.title)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.subject.code} - Chapter {self.chapter_number}: {self.title}"


class Topic(models.Model):
    """The competency leaf of the taxonomy, e.g. "Shear Force Diagrams".

    Everything that measures skill targets topics: question tagging,
    exam draw rules, mastery tracking, spaced-repetition grouping.
    """

    chapter = models.ForeignKey(
        Chapter, on_delete=models.CASCADE, related_name="topics"
    )
    name = models.CharField(_("name"), max_length=200)
    slug = models.SlugField(_("slug"), blank=True)
    order = models.PositiveIntegerField(_("order"), default=0)
    description = models.TextField(_("description"), blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["chapter", "order", "name"]
        unique_together = [("chapter", "name"), ("chapter", "slug")]
        verbose_name = _("topic")
        verbose_name_plural = _("topics")

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    @property
    def subject(self):
        return self.chapter.subject

    def __str__(self):
        return f"{self.chapter.subject.code} / {self.name}"
