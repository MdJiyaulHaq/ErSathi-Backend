from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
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


class Point(models.Model):
    """Immutable points ledger — append-only, never mutated.

    `source` (generic FK) records WHAT earned the points: an exam attempt,
    a badge award, a challenge — free-form provenance for future features.
    """

    class PointType(models.TextChoices):
        EXAM = "EXAM", _("Exam")
        BADGE = "BADGE", _("Badge")
        BONUS = "BONUS", _("Bonus")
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
    content_type = models.ForeignKey(
        "contenttypes.ContentType",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="point_sources",
    )
    object_id = models.PositiveIntegerField(null=True, blank=True)
    source = GenericForeignKey("content_type", "object_id")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("point")
        verbose_name_plural = _("points")
        indexes = [models.Index(fields=["user", "created_at"])]
        constraints = [
            # A source-linked award is a one-time award for that source —
            # this makes award_points idempotent against double-calling.
            models.UniqueConstraint(
                fields=["user", "type", "content_type", "object_id"],
                condition=models.Q(content_type__isnull=False),
                name="uniq_point_per_source",
            ),
        ]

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
