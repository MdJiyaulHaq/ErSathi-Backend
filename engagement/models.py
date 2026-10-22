"""User engagement with content: tags, likes, and personal notes.

These models attach to OTHER apps' content generically (via content types)
or by direct FK (notes), and deliberately depend on no domain app except
auth and taxonomy/questions for note targets.
"""

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.text import slugify


class Tag(models.Model):
    label = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=100, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.label)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.label


class TaggedItem(models.Model):
    """A tag applied to any model instance (question, material, …)."""

    tag = models.ForeignKey(Tag, on_delete=models.CASCADE, related_name="items")
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveIntegerField()
    content_object = GenericForeignKey()

    class Meta:
        verbose_name = "tagged item"
        verbose_name_plural = "tagged items"
        unique_together = ("tag", "content_type", "object_id")
        # Generic lookups ("tags on this object") hit this index.
        indexes = [models.Index(fields=["content_type", "object_id"])]

    def __str__(self):
        return f"{self.tag} on {self.content_type.model}#{self.object_id}"


class LikedItem(models.Model):
    """A user's like on any model instance.

    Owned by User directly — the old StudentProfile FK was the one
    ownership anomaly in the schema (everything else targets User).
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="liked_items",
    )
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveIntegerField()
    content_object = GenericForeignKey()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "liked item"
        verbose_name_plural = "liked items"
        unique_together = ("user", "content_type", "object_id")
        indexes = [models.Index(fields=["content_type", "object_id"])]

    def __str__(self):
        return f"{self.user} liked {self.content_object}"


class UserNote(models.Model):
    """A student's personal note attached to a question or a topic.

    Mirrors UWorld's "My Notebook" — one cheap table, high retention value.
    Exactly one of question/topic must be set.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notes",
    )
    question = models.ForeignKey(
        "questions.Question",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="notes",
    )
    topic = models.ForeignKey(
        "taxonomy.Topic",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="notes",
    )
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "user note"
        verbose_name_plural = "user notes"
        ordering = ["-updated_at"]
        indexes = [
            models.Index(fields=["user", "question"]),
            models.Index(fields=["user", "topic"]),
        ]

    def clean(self):
        super().clean()
        if self.question_id and self.topic_id:
            raise ValidationError(
                "A note targets either a question or a topic, not both."
            )
        if not self.question_id and not self.topic_id:
            raise ValidationError("A note needs a question or a topic.")

    def __str__(self):
        target = self.question or self.topic
        return f"Note by {self.user} on {target}"
