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
from django.utils import timezone
from django.utils.text import slugify

from core.mixins import UuidPrimaryKeyModel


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


class LikedItem(UuidPrimaryKeyModel):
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


class UserNote(UuidPrimaryKeyModel):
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


class FlaggedItem(UuidPrimaryKeyModel):
    """A user's report on any content object — broken questions,
    wrong answers, typos, inappropriate material.

    Reviewers triage these from the admin/API; the flag workflow is
    generic so flags work on questions today and anything else later.
    """

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        REVIEWED = "reviewed", "Reviewed"
        RESOLVED = "resolved", "Resolved"
        DISMISSED = "dismissed", "Dismissed"

    class Reason(models.TextChoices):
        WRONG_ANSWER = "wrong_answer", "Wrong answer"
        UNCLEAR = "unclear", "Unclear / poorly worded"
        TYPO = "typo", "Typo / formatting"
        INAPPROPRIATE = "inappropriate", "Inappropriate content"
        OTHER = "other", "Other"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="flags",
    )
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveIntegerField()
    content_object = GenericForeignKey()
    reason = models.CharField(max_length=20, choices=Reason.choices)
    detail = models.TextField(blank=True)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.OPEN, db_index=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="resolved_flags",
    )

    class Meta:
        verbose_name = "flagged item"
        verbose_name_plural = "flagged items"
        ordering = ["-created_at"]
        # One flag per user per object — duplicates add noise, not signal.
        unique_together = ("user", "content_type", "object_id")
        indexes = [
            models.Index(fields=["content_type", "object_id"]),
            models.Index(fields=["status", "created_at"]),
        ]

    def _transition(self, status, by):
        """Shared stamping for all triage moves — status, resolver,
        timestamp. Caller guards the source state."""
        self.status = status
        self.resolved_by = by
        self.resolved_at = timezone.now()
        self.save(
            update_fields=[
                "status",
                "resolved_by",
                "resolved_at",
                "updated_at",
            ]
        )

    def mark_reviewed(self, by):
        if self.status != self.Status.OPEN:
            raise ValidationError("Only open flags can be marked reviewed.")
        self._transition(self.Status.REVIEWED, by)

    def resolve(self, by):
        if self.status not in (self.Status.OPEN, self.Status.REVIEWED):
            raise ValidationError("This flag is already decided.")
        self._transition(self.Status.RESOLVED, by)

    def dismiss(self, by):
        if self.status not in (self.Status.OPEN, self.Status.REVIEWED):
            raise ValidationError("This flag is already decided.")
        self._transition(self.Status.DISMISSED, by)

    def __str__(self):
        return f"{self.user} flagged {self.content_type.model}#{self.object_id}"


class BookmarkedItem(UuidPrimaryKeyModel):
    """A user's saved-for-later marker on any content object.

    Distinct from LikedItem: a like is a signal of approval (feeds
    ranking), a bookmark is a personal retrieval queue.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="bookmarks",
    )
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveIntegerField()
    content_object = GenericForeignKey()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "bookmarked item"
        verbose_name_plural = "bookmarked items"
        ordering = ["-created_at"]
        unique_together = ("user", "content_type", "object_id")
        indexes = [models.Index(fields=["content_type", "object_id"])]

    def __str__(self):
        return f"{self.user} bookmarked {self.content_type.model}#{self.object_id}"


class Comment(UuidPrimaryKeyModel):
    """A discussion comment on any content object, with one level of
    threading via `parent` (replies to replies flatten onto the parent).

    Soft-deleted rather than removed so reply threads never show
    dangling "comment deleted" ghosts with missing context.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="comments",
    )
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveIntegerField()
    content_object = GenericForeignKey()
    parent = models.ForeignKey(
        "self",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="replies",
    )
    body = models.TextField()
    is_deleted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "comment"
        verbose_name_plural = "comments"
        ordering = ["created_at"]
        indexes = [
            models.Index(fields=["content_type", "object_id"]),
            models.Index(fields=["parent"]),
        ]

    def clean(self):
        super().clean()
        if not self.parent_id:
            return
        # A reply must discuss the same object as its parent — no
        # cross-object threads.
        if (
            self.parent.content_type_id != self.content_type_id
            or self.parent.object_id != self.object_id
        ):
            raise ValidationError(
                "A reply must target the same object as its parent comment."
            )
        if self.parent.parent_id:
            raise ValidationError("Replies can only nest one level deep.")

    def __str__(self):
        return f"{self.user} on {self.content_type.model}#{self.object_id}"
