"""Learner state: reading progress, practice history, skill mastery,
and spaced-repetition scheduling.

Design notes:
- ChapterProgress tracks content consumption per chapter.
- QuestionAttempt is an APPEND-ONLY practice log — the old
  unique(student, question) blocked re-answering forever; prep platforms
  live on repeat practice.
- SkillMastery is a derived per-(user, topic) state (Khan-style levels).
- ReviewCard/ReviewLog implement SM-2 scheduling (Anki's proven shape) —
  a question answered in practice schedules its card.
- All learner rows are owned by User directly (never StudentProfile).
"""

from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.mixins import UuidPrimaryKeyModel
from questions.models import AnswerOption, Question
from taxonomy.models import Chapter, Subject, Topic


class ChapterProgress(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="chapter_progress",
    )
    chapter = models.ForeignKey(
        Chapter, on_delete=models.CASCADE, related_name="student_progress"
    )
    completion_percentage = models.PositiveIntegerField(
        default=0, validators=[MinValueValidator(0), MaxValueValidator(100)]
    )
    start_date = models.DateTimeField(auto_now_add=True)
    completion_date = models.DateTimeField(null=True, blank=True)
    last_accessed = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ["user", "chapter"]
        verbose_name = _("chapter progress")
        verbose_name_plural = _("chapter progress")
        indexes = [
            # History list: user + ORDER BY -last_accessed.
            models.Index(fields=["user", "-last_accessed"]),
        ]

    @property
    def is_completed(self):
        return self.completion_percentage == 100

    def __str__(self):
        return f"{self.user.get_full_name()} - {self.chapter}"

    def save(self, *args, **kwargs):
        if self.completion_percentage == 100 and not self.completion_date:
            self.completion_date = timezone.now()
        super().save(*args, **kwargs)


class PracticeSession(UuidPrimaryKeyModel):
    """One practice sitting — groups attempts into a session.

    The exam engine has ExamAttempt; practice had no equivalent, so a
    session was just loose QuestionAttempt rows. The session stores the
    scope snapshot (what was filtered/drawn) and lifecycle; the scorecard
    is derived from linked attempts, never stored.
    """

    class Status(models.TextChoices):
        IN_PROGRESS = "in_progress", _("In progress")
        COMPLETED = "completed", _("Completed")
        ABANDONED = "abandoned", _("Abandoned")

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="practice_sessions",
    )
    # Scope snapshot — all nullable; null means "any" (e.g. whole program).
    subject = models.ForeignKey(
        Subject,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="practice_sessions",
    )
    chapter = models.ForeignKey(
        Chapter,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="practice_sessions",
    )
    topic = models.ForeignKey(
        Topic,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="practice_sessions",
    )
    difficulty = models.CharField(max_length=20, blank=True)
    question_count = models.PositiveSmallIntegerField(
        help_text=_("How many questions the session started with.")
    )
    feedback_immediately = models.BooleanField(
        default=True,
        help_text=_("Snapshot of the user's feedback-mode pref at start."),
    )
    status = models.CharField(
        max_length=15, choices=Status.choices, default=Status.IN_PROGRESS
    )
    started_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-started_at"]
        verbose_name = _("practice session")
        verbose_name_plural = _("practice sessions")
        indexes = [
            models.Index(fields=["user", "status"]),
            # History list: user + ORDER BY -started_at.
            models.Index(fields=["user", "-started_at"]),
        ]

    def __str__(self):
        return f"{self.user.get_full_name()} — practice #{self.pk} ({self.status})"

    def finish(self, *, status=Status.COMPLETED):
        """Stamp the finish time — answers stay as recorded."""
        if self.status != self.Status.IN_PROGRESS:
            raise ValidationError({"session": "Session is already finished."})
        self.status = status
        self.completed_at = timezone.now()
        self.save(update_fields=["status", "completed_at"])
        return self

    @classmethod
    def abandon_open(cls, user) -> int:
        """Auto-abandon the user's open sittings.

        Practice sittings are ephemeral — the drawn questions live only
        in client memory and sessions can't be resumed — so any row
        left in_progress is a zombie (tab closed, navigated away,
        refresh). Sweeping keeps history honest: done or left.
        """
        return cls.objects.filter(user=user, status=cls.Status.IN_PROGRESS).update(
            status=cls.Status.ABANDONED, completed_at=timezone.now()
        )


class QuestionAttempt(models.Model):
    """Append-only practice answer log — repetition is the point."""

    class Source(models.TextChoices):
        PRACTICE = "practice", _("Practice")
        REVIEW = "review", _("Spaced-repetition review")

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="question_attempts",
    )
    session = models.ForeignKey(
        PracticeSession,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="attempts",
        help_text=_("Practice sitting this answer belonged to, if any."),
    )
    question = models.ForeignKey(
        Question, on_delete=models.CASCADE, related_name="attempts"
    )
    selected_answer = models.ForeignKey(
        AnswerOption,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="attempts",
    )
    is_correct = models.BooleanField()
    source = models.CharField(
        max_length=10,
        choices=Source.choices,
        default=Source.PRACTICE,
        db_index=True,
    )
    answered_at = models.DateTimeField(auto_now_add=True)
    time_taken = models.PositiveIntegerField(
        help_text=_("Time taken in seconds"),
        null=True,
        validators=[MinValueValidator(0)],
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-answered_at"]
        verbose_name = _("question attempt")
        verbose_name_plural = _("question attempts")
        indexes = [
            models.Index(fields=["user", "question"]),
            # History list: user + ORDER BY -answered_at (also serves
            # the daily study-goal range scan).
            models.Index(fields=["user", "-answered_at"]),
        ]

    def __str__(self):
        correctness = "correct" if self.is_correct else "wrong"
        return f"{self.user.get_full_name()} - {self.question} [{correctness}]"


class SkillMastery(models.Model):
    """Derived per-(user, topic) mastery state — Khan-style levels.

    Updated by progress.services after every practice answer on a
    topic-tagged question. Points accrue toward 100 per skill.
    """

    class Level(models.TextChoices):
        NOT_STARTED = "not_started", _("Not started")
        ATTEMPTED = "attempted", _("Attempted")
        FAMILIAR = "familiar", _("Familiar")
        PROFICIENT = "proficient", _("Proficient")
        MASTERED = "mastered", _("Mastered")

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="skill_mastery",
    )
    topic = models.ForeignKey(Topic, on_delete=models.CASCADE, related_name="masteries")
    level = models.CharField(
        max_length=15, choices=Level.choices, default=Level.NOT_STARTED
    )
    mastery_points = models.PositiveSmallIntegerField(
        default=0, validators=[MaxValueValidator(100)]
    )
    questions_attempted = models.PositiveIntegerField(default=0)
    questions_correct = models.PositiveIntegerField(default=0)
    last_reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ["user", "topic"]
        verbose_name = _("skill mastery")
        verbose_name_plural = _("skill mastery")
        ordering = ["-last_reviewed_at"]

    def __str__(self):
        return f"{self.user.get_full_name()} — {self.topic} ({self.level})"


class ReviewCard(models.Model):
    """SM-2 scheduling state for one (user, question) pair.

    Every answered question gets a card automatically; due cards resurface
    as spaced-repetition review. Anki's proven model.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="review_cards",
    )
    question = models.ForeignKey(
        Question, on_delete=models.CASCADE, related_name="review_cards"
    )
    due_at = models.DateTimeField(default=timezone.now)
    interval_days = models.PositiveIntegerField(default=0)
    ease_factor = models.FloatField(default=2.5)
    reps = models.PositiveIntegerField(default=0)
    lapses = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ["user", "question"]
        verbose_name = _("review card")
        verbose_name_plural = _("review cards")
        ordering = ["due_at"]
        indexes = [
            # Due queue: user + due_at range, oldest first — replaces
            # the single-column due_at index, which served nobody.
            models.Index(fields=["user", "due_at"]),
        ]

    def __str__(self):
        return f"Card for {self.user}: {self.question} (due {self.due_at:%Y-%m-%d})"

    def apply_review(self, *, rating):
        """SM-2: rating 0-2 lapses the card; 3 (hard), 4 (good), 5 (easy)
        grow the interval by the ease factor."""
        if rating < 3:
            self.lapses += 1
            self.reps = 0
            self.interval_days = 1
        else:
            q = rating
            self.ease_factor = max(
                1.3, self.ease_factor + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02))
            )
            self.reps += 1
            if self.reps == 1:
                self.interval_days = 1
            elif self.reps == 2:
                self.interval_days = 6
            else:
                self.interval_days = max(
                    1, round(self.interval_days * self.ease_factor)
                )
        self.due_at = timezone.now() + timedelta(days=self.interval_days)
        self.save()


class ReviewLog(models.Model):
    """Immutable history of every review — the FSRS-upgrade path (the
    algorithm trains on exactly this shape)."""

    class Source(models.TextChoices):
        PRACTICE = "practice", _("Practice")
        REVIEW = "review", _("Spaced-repetition review")

    card = models.ForeignKey(ReviewCard, on_delete=models.CASCADE, related_name="logs")
    rating = models.PositiveSmallIntegerField(
        help_text=_("SM-2 rating: 0-2 lapse, 3 hard, 4 good, 5 easy")
    )
    is_correct = models.BooleanField()
    selected_option = models.ForeignKey(
        AnswerOption,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="review_logs",
    )
    time_taken = models.PositiveIntegerField(null=True, blank=True)
    source = models.CharField(
        max_length=10, choices=Source.choices, default=Source.PRACTICE
    )
    reviewed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-reviewed_at"]
        verbose_name = _("review log")
        verbose_name_plural = _("review logs")

    def __str__(self):
        return f"{self.card} — rating {self.rating} at {self.reviewed_at:%Y-%m-%d}"


class StudyGoal(models.Model):
    """A user's daily practice target — Duolingo's daily-goal mechanic.

    One row per user (upserted, never duplicated). Today's progress is
    derived live from QuestionAttempt rather than stored, so it can
    never drift out of sync with the practice log.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="study_goal",
    )
    daily_question_target = models.PositiveSmallIntegerField(
        default=20,
        validators=[MinValueValidator(1), MaxValueValidator(500)],
        help_text=_("Questions the user aims to answer per day."),
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("study goal")
        verbose_name_plural = _("study goals")

    def __str__(self):
        return f"{self.user.get_full_name()} — {self.daily_question_target}/day"
