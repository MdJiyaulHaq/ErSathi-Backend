"""User engagement with content: tags, likes, and personal notes.

These models attach to OTHER apps' content via concrete, mutually
exclusive foreign keys — one column per target type with an
db-level CHECK that exactly one is set. Type-safe, joinable,
and each target gets real referential integrity.
"""

from django.conf import settings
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
    """A tag applied to a question or study material.

    Exactly one target FK must be set — the arc pattern, enforced
    in the database (not just model clean) so bad rows can't exist.
    """

    tag = models.ForeignKey(Tag, on_delete=models.CASCADE, related_name="items")
    question = models.ForeignKey(
        "questions.Question",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="tagged_items",
    )
    study_material = models.ForeignKey(
        "study_materials.StudyMaterial",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="tagged_items",
    )

    class Meta:
        verbose_name = "tagged item"
        verbose_name_plural = "tagged items"
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(question__isnull=False, study_material__isnull=True)
                    | models.Q(question__isnull=True, study_material__isnull=False)
                ),
                name="taggeditem_exactly_one_target",
            ),
            models.UniqueConstraint(
                fields=["tag", "question"],
                condition=models.Q(question__isnull=False),
                name="uniq_tag_per_question",
            ),
            models.UniqueConstraint(
                fields=["tag", "study_material"],
                condition=models.Q(study_material__isnull=False),
                name="uniq_tag_per_material",
            ),
        ]

    @property
    def content_object(self):
        return self.question or self.study_material

    def clean(self):
        super().clean()
        if bool(self.question_id) == bool(self.study_material_id):
            raise ValidationError(
                "A tag needs exactly one target (question or material)."
            )

    def __str__(self):
        return f"{self.tag} on {self.content_object}"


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
    question = models.ForeignKey(
        "questions.Question",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="likes",
    )
    comment = models.ForeignKey(
        "engagement.Comment",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="likes",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "liked item"
        verbose_name_plural = "liked items"
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(question__isnull=False, comment__isnull=True)
                    | models.Q(question__isnull=True, comment__isnull=False)
                ),
                name="likeditem_exactly_one_target",
            ),
            models.UniqueConstraint(
                fields=["user", "question"],
                condition=models.Q(question__isnull=False),
                name="uniq_like_user_question",
            ),
            models.UniqueConstraint(
                fields=["user", "comment"],
                condition=models.Q(comment__isnull=False),
                name="uniq_like_user_comment",
            ),
        ]

    @property
    def content_object(self):
        return self.question or self.comment

    def clean(self):
        super().clean()
        if bool(self.question_id) == bool(self.comment_id):
            raise ValidationError(
                "A like needs exactly one target (question or comment)."
            )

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
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(question__isnull=False, topic__isnull=True)
                    | models.Q(question__isnull=True, topic__isnull=False)
                ),
                name="usernote_exactly_one_target",
            ),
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
    question = models.ForeignKey(
        "questions.Question",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="flags",
    )
    comment = models.ForeignKey(
        "engagement.Comment",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="flags",
    )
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

    # Distinct-user reports needed before a flag enters staff triage —
    # a lone reporter (or prankster) can't push content "for review"
    # by themselves. The per-user-per-target unique constraints below
    # make every row a distinct reporter, so counting rows = users.
    ESCALATION_THRESHOLD = 3

    @classmethod
    def escalated_open_q(cls):
        """Q matching flags whose target hit the report threshold.

        Returns OPEN-target rows for questions/comments that have
        >= ESCALATION_THRESHOLD open reports from distinct users.
        """
        open_qs = cls.objects.filter(status=cls.Status.OPEN)
        targets = models.Q()
        for field in ("question", "comment"):
            ids = (
                open_qs.filter(**{f"{field}__isnull": False})
                .values(field)
                .annotate(reports=models.Count("pk"))
                .filter(reports__gte=cls.ESCALATION_THRESHOLD)
                .values(field)
            )
            targets |= models.Q(**{f"{field}__in": ids})
        return targets

    class Meta:
        verbose_name = "flagged item"
        verbose_name_plural = "flagged items"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(question__isnull=False, comment__isnull=True)
                    | models.Q(question__isnull=True, comment__isnull=False)
                ),
                name="flaggeditem_exactly_one_target",
            ),
            # One flag per user per object — duplicates add noise, not signal.
            models.UniqueConstraint(
                fields=["user", "question"],
                condition=models.Q(question__isnull=False),
                name="uniq_flag_user_question",
            ),
            models.UniqueConstraint(
                fields=["user", "comment"],
                condition=models.Q(comment__isnull=False),
                name="uniq_flag_user_comment",
            ),
        ]
        indexes = [models.Index(fields=["status", "created_at"])]

    def _transition(self, status, by):
        """Shared stamping for all triage moves — status, resolver,
        timestamp. Caller guards the source state."""
        self.status = status
        self.resolved_by = by
        self.resolved_at = timezone.now()
        # FlaggedItem has no updated_at — keep update_fields real.
        self.save(update_fields=["status", "resolved_by", "resolved_at"])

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

    @property
    def content_object(self):
        return self.question or self.comment

    def clean(self):
        super().clean()
        if bool(self.question_id) == bool(self.comment_id):
            raise ValidationError(
                "A flag needs exactly one target (question or comment)."
            )

    def __str__(self):
        return f"{self.user} flagged {self.content_object}"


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
    question = models.ForeignKey(
        "questions.Question",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="bookmarks",
    )
    study_material = models.ForeignKey(
        "study_materials.StudyMaterial",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="bookmarks",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "bookmarked item"
        verbose_name_plural = "bookmarked items"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(question__isnull=False, study_material__isnull=True)
                    | models.Q(question__isnull=True, study_material__isnull=False)
                ),
                name="bookmarkeditem_exactly_one_target",
            ),
            models.UniqueConstraint(
                fields=["user", "question"],
                condition=models.Q(question__isnull=False),
                name="uniq_bookmark_user_question",
            ),
            models.UniqueConstraint(
                fields=["user", "study_material"],
                condition=models.Q(study_material__isnull=False),
                name="uniq_bookmark_user_material",
            ),
        ]

    @property
    def content_object(self):
        return self.question or self.study_material

    def clean(self):
        super().clean()
        if bool(self.question_id) == bool(self.study_material_id):
            raise ValidationError(
                "A bookmark needs exactly one target (question or material)."
            )

    def __str__(self):
        return f"{self.user} bookmarked {self.content_object}"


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
    question = models.ForeignKey(
        "questions.Question",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="comments",
    )
    study_material = models.ForeignKey(
        "study_materials.StudyMaterial",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="comments",
    )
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
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(question__isnull=False, study_material__isnull=True)
                    | models.Q(question__isnull=True, study_material__isnull=False)
                ),
                name="comment_exactly_one_target",
            ),
        ]
        indexes = [models.Index(fields=["parent"])]

    @property
    def content_object(self):
        return self.question or self.study_material

    def clean(self):
        super().clean()
        if bool(self.question_id) == bool(self.study_material_id):
            raise ValidationError(
                "A comment needs exactly one target (question or material)."
            )
        if not self.parent_id:
            return
        # A reply must discuss the same object as its parent — compare
        # the concrete target FKs, no cross-object threads.
        if (
            self.parent.question_id != self.question_id
            or self.parent.study_material_id != self.study_material_id
        ):
            raise ValidationError(
                "A reply must target the same object as its parent comment."
            )
        if self.parent.parent_id:
            raise ValidationError("Replies can only nest one level deep.")

    def __str__(self):
        return f"{self.user} on {self.content_object}"
