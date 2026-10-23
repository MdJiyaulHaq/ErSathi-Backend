from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.validators import RegexValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from core.mixins import UuidPrimaryKeyModel
from taxonomy.models import Program

# core models


class User(UuidPrimaryKeyModel, AbstractUser):
    username = models.CharField(
        _("username"),
        max_length=150,
        unique=True,
        help_text=_(
            "Required. 150 characters or fewer. Letters, digits and @/./+/-/_ only."
        ),
        validators=[AbstractUser.username_validator],
        error_messages={
            "unique": _("A user with that username already exists."),
        },
    )
    email = models.EmailField(_("email address"), unique=True)
    date_joined = models.DateTimeField(auto_now_add=True)
    modified_at = models.DateTimeField(auto_now=True)
    USERNAME_FIELD = "username"
    REQUIRED_FIELDS = ["email"]

    class Meta:
        verbose_name = _("user")
        verbose_name_plural = _("users")
        ordering = ["-date_joined"]

    @property
    def avatar_url(self) -> str:
        """Photo URL for admin/toolbar avatars (django-unfold reads
        `user.avatar_url`). Lives on the student profile, not User."""
        profile = getattr(self, "student_profile", None)
        if profile and profile.avatar:
            return profile.avatar.url
        return ""

    def __str__(self):
        return f"{self.get_full_name()} ({self.email})"


class StudentProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="student_profile",
    )
    first_name = models.CharField(max_length=55, default="")
    last_name = models.CharField(max_length=55, default="")
    university = models.CharField(max_length=255, default="")
    program = models.ForeignKey(
        Program,
        on_delete=models.PROTECT,
        related_name="students",
    )

    show_feedback_immediately = models.BooleanField(
        _("instant feedback"),
        default=True,
        help_text=_(
            "Practice: show correct/incorrect after each question "
            "(on) or reveal the scorecard only at session end (off)."
        ),
    )
    practice_question_count = models.PositiveSmallIntegerField(
        _("questions per session"),
        default=10,
        help_text=_("Default number of questions per practice session."),
    )
    phone = models.CharField(
        _("phone"),
        max_length=20,
        validators=[
            RegexValidator(
                regex=r"^\+[1-9]\d{7,14}$",
                message=(
                    "Enter the phone number in international format "
                    "(+XXXXXXXXXXXXXXX)."
                ),
            ),
        ],
        blank=True,
        help_text=_(
            "Phone number in E.164 format, e.g. +9779841000001. "
            "The API normalizes common input formats before storing."
        ),
    )
    date_of_birth = models.DateField(
        _("date of birth"),
        blank=True,
        null=True,
        help_text=_("Format: YYYY-MM-DD"),
    )
    bio = models.TextField(blank=True)
    deleted_at = models.DateTimeField(
        _("deleted at"),
        blank=True,
        null=True,
        help_text=_(
            "Soft-delete marker — set when the account is scheduled for "
            "deletion. Signing back in within the grace period restores it."
        ),
    )
    avatar = models.ImageField(
        _("avatar"), upload_to="avatars/", blank=True, null=True
    )
    registration_date = models.DateTimeField(auto_now_add=True)
    last_active = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("student profile")
        verbose_name_plural = _("student profiles")


class Notification(UuidPrimaryKeyModel):
    """Per-user notification inbox — NOT an audit log.

    User-facing events (badge earned, review decided, streak milestone,
    staff announcement) with read state. Audit/ledger responsibilities
    live elsewhere: QuestionReview (append-only review decisions),
    Point (immutable points ledger), AttemptQuestion (frozen snapshots).
    """

    class NotificationType(models.TextChoices):
        EXAM = "EXAM", "Exam"
        MATERIAL = "STUDY_MATERIAL", "Study Material"
        BADGE = "BADGE", "Badge"
        STREAK = "STREAK", "Streak"
        REVIEW = "REVIEW", "Question Review"
        SYSTEM = "SYSTEM", "System"
        ANNOUNCEMENT = "ANNOUNCEMENT", "Announcement"

    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="notifications"
    )
    type = models.CharField(
        max_length=20, choices=NotificationType.choices, default=NotificationType.SYSTEM
    )
    message = models.TextField()
    link = models.URLField(blank=True, null=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            # Hot path: WHERE user=? AND is_read=? ORDER BY -created_at
            # (inbox list + unread count).
            models.Index(
                fields=["user", "is_read", "-created_at"],
                name="notification_inbox_idx",
            ),
        ]

    def __str__(self):
        snippet = self.message[:30] + ("..." if len(self.message) > 30 else "")
        return f"{self.user.email} | {snippet}"
