from itertools import combinations

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

# Gamification models


class Badge(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    icon = models.ImageField(upload_to="badges/icons/")
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="created_badges",
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("badge")
        verbose_name_plural = _("badges")

    def __str__(self):
        return self.name


class UserBadge(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="badges"
    )
    badge = models.ForeignKey(Badge, on_delete=models.CASCADE, related_name="users")
    awarded_at = models.DateTimeField(auto_now_add=True)
    active = models.BooleanField(default=True)
    last_updated = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.get_full_name()} - {self.badge.name}"

    class Meta:
        unique_together = ("user", "badge")
        verbose_name = _("user badge")
        verbose_name_plural = _("user badges")
        ordering = ["-awarded_at"]


# Every FK a Point can be sourced to. New provenance = add a nullable
# FK here + a (user, type, field) unique in Point.Meta — the
# at-most-one-source CHECK below then covers it automatically.
POINT_SOURCE_FIELDS = (
    "question",
    "question_review",
    "flagged_item",
    "study_material",
    "exam_attempt",
    "practice_session",
    "role_application",
)


def _at_most_one_source():
    """CHECK forbidding any two source FKs being set at once.

    Built pairwise from POINT_SOURCE_FIELDS — adding a source field
    can't silently widen provenance ambiguity.
    """
    q = models.Q()
    for a, b in combinations(POINT_SOURCE_FIELDS, 2):
        q &= ~models.Q(**{f"{a}__isnull": False, f"{b}__isnull": False})
    return q


class Point(models.Model):
    """Immutable points ledger — append-only, never mutated.

    `source_*` FKs record WHAT earned the points (a question
    contribution, a review) — at most one is set; system awards
    have neither. Concrete FKs keep provenance joinable and
    referentially safe (the old generic-FK couldn't FK to UUIDs).
    """

    class PointType(models.TextChoices):
        EXAM = "EXAM", _("Exam")
        BADGE = "BADGE", _("Badge")
        BONUS = "BONUS", _("Bonus")
        PRACTICE = "PRACTICE", _("Practice")
        SYSTEM = "SYSTEM", _("System Generated")
        CONTRIBUTION = "CONTRIBUTION", _("Question Contribution")

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="points"
    )
    value = models.PositiveIntegerField(default=0)
    reason = models.CharField(max_length=255, blank=True)
    type = models.CharField(
        max_length=20, choices=PointType.choices, default=PointType.SYSTEM
    )
    question = models.ForeignKey(
        "questions.Question",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="earned_points",
    )
    question_review = models.ForeignKey(
        "questions.QuestionReview",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="earned_points",
    )
    flagged_item = models.ForeignKey(
        "engagement.FlaggedItem",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="earned_points",
    )
    study_material = models.ForeignKey(
        "study_materials.StudyMaterial",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="earned_points",
    )
    exam_attempt = models.ForeignKey(
        "assessments.ExamAttempt",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="earned_points",
    )
    practice_session = models.ForeignKey(
        "progress.PracticeSession",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="earned_points",
    )
    role_application = models.ForeignKey(
        "core.RoleApplication",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="earned_points",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("point")
        verbose_name_plural = _("points")
        indexes = [models.Index(fields=["user", "created_at"])]
        constraints = [
            # At most one source — zero is fine (source-less awards).
            # Generated pairwise so adding a source FK can't skip it.
            models.CheckConstraint(
                condition=_at_most_one_source(),
                name="point_at_most_one_source",
            ),
            # A source-linked award is one-time for that source —
            # makes award_points idempotent against double-calling.
            models.UniqueConstraint(
                fields=["user", "type", "question"],
                condition=models.Q(question__isnull=False),
                name="uniq_point_per_question_source",
            ),
            models.UniqueConstraint(
                fields=["user", "type", "question_review"],
                condition=models.Q(question_review__isnull=False),
                name="uniq_point_per_review_source",
            ),
            models.UniqueConstraint(
                fields=["user", "type", "flagged_item"],
                condition=models.Q(flagged_item__isnull=False),
                name="uniq_point_per_flag_source",
            ),
            models.UniqueConstraint(
                fields=["user", "type", "study_material"],
                condition=models.Q(study_material__isnull=False),
                name="uniq_point_per_material_source",
            ),
            models.UniqueConstraint(
                fields=["user", "type", "exam_attempt"],
                condition=models.Q(exam_attempt__isnull=False),
                name="uniq_point_per_exam_source",
            ),
            models.UniqueConstraint(
                fields=["user", "type", "practice_session"],
                condition=models.Q(practice_session__isnull=False),
                name="uniq_point_per_session_source",
            ),
            models.UniqueConstraint(
                fields=["user", "type", "role_application"],
                condition=models.Q(role_application__isnull=False),
                name="uniq_point_per_role_source",
            ),
            # Un-sourced BONUS rows (streak milestones) dedup by reason;
            # sourced ones legitimately share a reason across different
            # sources and dedup via their per-source uniques instead.
            models.UniqueConstraint(
                fields=["user", "type", "reason"],
                condition=models.Q(
                    type="BONUS",
                    **{f"{f}__isnull": True for f in POINT_SOURCE_FIELDS},
                ),
                name="uniq_point_bonus_per_reason",
            ),
        ]

    @property
    def source(self):
        """The object that earned these points — or None for
        source-less awards."""
        for field in POINT_SOURCE_FIELDS:
            if getattr(self, f"{field}_id"):
                return getattr(self, field)
        return None

    def __str__(self):
        return f"{self.user.get_full_name()} - {self.value} points"


class Leaderboard(models.Model):
    """Materialized point totals per (user, period, period_key).

    Incremented in the same transaction as each Point insert (never
    re-SUMmed from the ledger). Each user gets one row per period
    bucket: all-time, the current ISO week, and the current month —
    so weekly/monthly boards reset naturally as time passes.
    """

    class Period(models.TextChoices):
        ALL_TIME = "all_time", _("All time")
        WEEKLY = "weekly", _("Weekly")
        MONTHLY = "monthly", _("Monthly")

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="leaderboard_entries",
    )
    period = models.CharField(
        max_length=10,
        choices=Period.choices,
        default=Period.ALL_TIME,
        db_index=True,
    )
    # Bucket the row belongs to: "all" for all-time, "2026-W43" for
    # weekly, "2026-10" for monthly. Old buckets persist as history.
    # Default "all" safely migrates pre-existing rows to all-time.
    period_key = models.CharField(max_length=10, default="all")
    total_points = models.PositiveIntegerField(default=0)
    last_updated = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-total_points"]
        verbose_name = _("leaderboard")
        verbose_name_plural = _("leaderboards")
        unique_together = [("user", "period", "period_key")]
        indexes = [
            models.Index(fields=["period", "period_key", "-total_points"]),
        ]

    def __str__(self):
        return (
            f"{self.user.get_full_name()} - {self.total_points} points "
            f"({self.period}:{self.period_key})"
        )


class Streak(models.Model):
    """Daily-activity streak — Duolingo's retention hook.

    Touched automatically by any learning activity (practice answers,
    exam submissions) via gamification.signals.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="streak",
    )
    current_count = models.PositiveIntegerField(default=0)
    longest_count = models.PositiveIntegerField(default=0)
    last_active_date = models.DateField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("streak")
        verbose_name_plural = _("streaks")

    def __str__(self):
        return f"{self.user.get_full_name()} — {self.current_count} day streak"
