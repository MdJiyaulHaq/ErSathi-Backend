"""Exam engine: sections with fixed or pooled draw rules, frozen papers,
retakes, and negative-marking grading (IOE deducts 10% per wrong answer).

An exam is not a list of questions — it is a list of sections. Fixed
sections pin explicit ordered questions; pool sections draw N published
questions matching chapter/topic/difficulty/type rules. The paper is
frozen per attempt from a seed, so reloading never re-draws.
"""

import random
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.db.models import Q
from django.utils import timezone

from core.mixins import UuidPrimaryKeyModel
from questions.models import AnswerOption, Question
from taxonomy.models import Program


class Exam(UuidPrimaryKeyModel):
    class ExamType(models.TextChoices):
        MOCK_TEST = "MOCK", "Mock Test"
        SUBJECT_TEST = "SUBJECT", "Subject Test"
        CHAPTER_QUIZ = "CHAPTER", "Chapter Quiz"
        PAST_PAPER = "PAST", "Past Paper"
        ENTRANCE = "ENTRANCE", "Entrance Exam"

    class ScoringRule(models.TextChoices):
        ALL_OR_NOTHING = "all_or_nothing", "All or nothing (no negative marking)"
        PARTIAL_NEGATIVE = "partial_negative", "Wrong answers deduct a fraction"

    class FeedbackMode(models.TextChoices):
        TIMED = "timed", "Timed — feedback after submit"
        TUTOR = "tutor", "Tutor — immediate feedback"

    title = models.CharField(max_length=200, unique=True)
    description = models.TextField(null=True, blank=True)
    exam_type = models.CharField(
        max_length=10,
        choices=ExamType.choices,
        default=ExamType.MOCK_TEST,
        db_index=True,
    )
    program = models.ForeignKey(
        Program,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="exams",
        help_text="Optional scope — entrance mocks can be field-wide.",
    )
    duration = models.PositiveIntegerField(help_text="Duration in minutes")
    pass_score = models.PositiveIntegerField(
        default=50, validators=[MinValueValidator(0), MaxValueValidator(100)]
    )
    scoring_rule = models.CharField(
        max_length=20,
        choices=ScoringRule.choices,
        default=ScoringRule.ALL_OR_NOTHING,
    )
    negative_fraction = models.DecimalField(
        max_digits=4,
        decimal_places=2,
        default=Decimal("0.10"),
        validators=[MinValueValidator(0), MaxValueValidator(1)],
        help_text="Fraction of a question's marks deducted per wrong answer "
        "(IOE entrance: 10%).",
    )
    feedback_mode = models.CharField(
        max_length=10,
        choices=FeedbackMode.choices,
        default=FeedbackMode.TIMED,
    )
    shuffle_options = models.BooleanField(
        default=True,
        help_text="Shuffle option order per attempt (unless an option is "
        "pinned with shuffle=False).",
    )
    max_attempts = models.PositiveSmallIntegerField(
        default=1, validators=[MinValueValidator(1)]
    )
    opens_at = models.DateTimeField(
        null=True, blank=True, help_text="Optional availability window start."
    )
    closes_at = models.DateTimeField(
        null=True, blank=True, help_text="Optional availability window end."
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="created_exams",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "exam"
        verbose_name_plural = "exams"

    def __str__(self):
        return f"{self.get_exam_type_display()}: {self.title}"

    @property
    def is_open(self):
        now = timezone.now()
        if self.opens_at and now < self.opens_at:
            return False
        if self.closes_at and now > self.closes_at:
            return False
        return True

    def published_questions_count(self):
        """Published questions reachable from this exam's pools."""
        total = Question.objects.none()
        for pool in SectionPool.objects.filter(section__exam=self):
            try:
                scope = pool.scope_q()
            except ValidationError:
                # Unscoped pool — invalid config; contributes nothing.
                continue
            total |= Question.objects.filter(scope, status=Question.Status.PUBLISHED)
        return total.distinct().count()

    @transaction.atomic
    def start_attempt(self, user, mode=FeedbackMode.TIMED):
        """Create an attempt and freeze this attempt's paper from a seed."""
        if not self.is_open:
            raise ValidationError({"exam": "This exam is not open for attempts."})
        existing = self.attempts.filter(user=user).count()
        if existing >= self.max_attempts:
            raise ValidationError(
                {"exam": f"Maximum attempts ({self.max_attempts}) reached."}
            )
        attempt = ExamAttempt.objects.create(
            user=user,
            exam=self,
            attempt_no=existing + 1,
            seed=random.getrandbits(62),
            mode=mode,
        )
        self._freeze_paper(attempt)
        if not attempt.paper.exists():
            # Misconfigured exam (e.g. all sections empty) — raising here
            # rolls the attempt back instead of burning attempt_no.
            raise ValidationError(
                {"exam": "This exam has no questions configured yet."}
            )
        return attempt

    def _freeze_paper(self, attempt):
        """Snapshot questions, marks, and option order for one attempt."""
        slot = 0
        for section in self.sections.select_related("exam").prefetch_related(
            "items__question", "pools__chapters", "pools__topics"
        ):
            rng = random.Random(attempt.seed * 1009 + section.pk)
            if section.kind == ExamSection.Kind.FIXED:
                drawn = [
                    (item.question, item.marks_override)
                    for item in section.items.select_related("question").order_by(
                        "position"
                    )
                ]
            else:
                drawn = []
                for pool in section.pools.all():
                    candidates = list(pool.draw_questions())
                    if len(candidates) < pool.draw_count:
                        raise ValidationError(
                            {
                                "pool": (
                                    f"Section '{section.title}' pool needs "
                                    f"{pool.draw_count} published questions, "
                                    f"found {len(candidates)}."
                                )
                            }
                        )
                    rng.shuffle(candidates)
                    for question in candidates[: pool.draw_count]:
                        drawn.append((question, pool.marks_per_question))

            if section.shuffle_questions:
                rng.shuffle(drawn)

            for question, marks_override in drawn:
                slot += 1
                option_ids = list(
                    question.options.order_by("position", "id").values_list(
                        "id", flat=True
                    )
                )
                if self.shuffle_options and all(
                    opt.shuffle for opt in question.options.all()
                ):
                    rng.shuffle(option_ids)
                AttemptQuestion.objects.create(
                    attempt=attempt,
                    question=question,
                    section=section,
                    slot=slot,
                    marks=marks_override or question.marks,
                    shuffled_option_ids=option_ids,
                )


class ExamSection(models.Model):
    class Kind(models.TextChoices):
        FIXED = "fixed", "Fixed question list"
        POOL = "pool", "Drawn from pools"

    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name="sections")
    title = models.CharField(max_length=200)
    instructions = models.TextField(blank=True)
    position = models.PositiveSmallIntegerField(default=0)
    kind = models.CharField(max_length=6, choices=Kind.choices)
    shuffle_questions = models.BooleanField(default=True)

    class Meta:
        ordering = ["exam", "position"]
        unique_together = [("exam", "position")]
        verbose_name = "exam section"
        verbose_name_plural = "exam sections"

    def __str__(self):
        return f"{self.exam.title} — {self.title}"


class SectionItem(models.Model):
    """A pinned question slot inside a fixed section."""

    section = models.ForeignKey(
        ExamSection, on_delete=models.CASCADE, related_name="items"
    )
    question = models.ForeignKey(
        Question, on_delete=models.PROTECT, related_name="section_items"
    )
    position = models.PositiveSmallIntegerField(default=0)
    marks_override = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Per-exam marks; falls back to the question's own marks.",
    )

    class Meta:
        ordering = ["position", "id"]
        unique_together = [("section", "question")]
        verbose_name = "section item"
        verbose_name_plural = "section items"

    def __str__(self):
        return f"{self.section.title} #{self.position}: {self.question}"


class SectionPool(models.Model):
    """A draw rule: pull N published questions matching the filters."""

    section = models.ForeignKey(
        ExamSection, on_delete=models.CASCADE, related_name="pools"
    )
    chapters = models.ManyToManyField(
        "taxonomy.Chapter", blank=True, related_name="pools"
    )
    topics = models.ManyToManyField("taxonomy.Topic", blank=True, related_name="pools")
    difficulty = models.CharField(
        max_length=10,
        choices=Question.Difficulty.choices,
        blank=True,
        help_text="Empty = any difficulty.",
    )
    question_type = models.CharField(
        max_length=32,
        choices=Question.QuestionType.choices,
        blank=True,
        help_text="Empty = any supported type.",
    )
    draw_count = models.PositiveSmallIntegerField(
        default=1, validators=[MinValueValidator(1)]
    )
    marks_per_question = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Flat marks for everything drawn from this pool.",
    )

    class Meta:
        verbose_name = "section pool"
        verbose_name_plural = "section pools"

    def clean(self):
        super().clean()
        self.scope_q()

    def scope_q(self):
        """The OR-of-chapters/topics filter for this pool's draw scope.

        Single source of truth for clean() and draw_questions() — an
        unscoped pool must never fall back to the whole question bank.
        """
        scope = Q()
        if self.chapters.exists():
            scope |= Q(chapter__in=self.chapters.all())
        if self.topics.exists():
            scope |= Q(topic__in=self.topics.all())
        if not scope:
            raise ValidationError("A pool must scope to at least one chapter or topic.")
        return scope

    def draw_questions(self):
        """Published questions matching this pool's scope, ready to draw."""
        qs = Question.objects.filter(self.scope_q(), status=Question.Status.PUBLISHED)
        if self.difficulty:
            qs = qs.filter(difficulty=self.difficulty)
        if self.question_type:
            qs = qs.filter(question_type=self.question_type)
        return qs.select_related("chapter", "topic").distinct()

    def __str__(self):
        return f"Pool for {self.section.title} (draw {self.draw_count})"


class ExamAttempt(UuidPrimaryKeyModel):
    class Status(models.TextChoices):
        IN_PROGRESS = "in_progress", "In progress"
        COMPLETED = "completed", "Completed"
        ABANDONED = "abandoned", "Abandoned"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="exam_attempts"
    )
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name="attempts")
    attempt_no = models.PositiveSmallIntegerField(default=1)
    seed = models.BigIntegerField(editable=False)
    mode = models.CharField(
        max_length=10,
        choices=Exam.FeedbackMode.choices,
        default=Exam.FeedbackMode.TIMED,
    )
    status = models.CharField(
        max_length=15, choices=Status.choices, default=Status.IN_PROGRESS
    )
    started_at = models.DateTimeField(auto_now_add=True)
    deadline = models.DateTimeField(null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    raw_score = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Marks achieved — can be negative with negative marking.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        unique_together = [("exam", "user", "attempt_no")]
        verbose_name = "exam attempt"
        verbose_name_plural = "exam attempts"

    def save(self, *args, **kwargs):
        if not self.deadline and self.exam_id and self.exam.duration:
            started = self.started_at or timezone.now()
            self.deadline = started + timedelta(minutes=self.exam.duration)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.user} — {self.exam} (#{self.attempt_no})"

    @property
    def total_marks(self) -> Decimal:
        return sum(item.marks for item in self.paper.all())

    @property
    def score_percentage(self) -> float | None:
        total = self.total_marks
        if self.raw_score is None or not total:
            return None
        return round(float(self.raw_score / total) * 100, 2)

    def _expire_if_deadline_passed(self):
        """Past-deadline in-progress attempts grade themselves as-is
        (auto-submit, like Moodle's timed attempts). Returns True when
        the attempt was expired."""
        if self.status == self.Status.IN_PROGRESS and self.deadline:
            if timezone.now() > self.deadline:
                self.submit()
                return True
        return False

    @transaction.atomic
    def record_answer(self, *, slot, selected_option, time_taken=None):
        """Save the answer for one paper slot (the frozen paper is the
        authority — only slots on this attempt's paper are writable)."""
        if self.status != self.Status.IN_PROGRESS:
            raise ValidationError({"attempt": "This attempt is no longer in progress."})
        if self._expire_if_deadline_passed():
            raise ValidationError(
                {"attempt": "Time expired — the attempt was auto-submitted."}
            )
        item = self.paper.filter(slot=slot).select_related("question").first()
        if item is None:
            raise ValidationError({"slot": "No such question on this paper."})
        if (
            selected_option is not None
            and selected_option.question_id != item.question_id
        ):
            raise ValidationError(
                {"selected_option": "Option does not belong to this question."}
            )
        item.selected_option = selected_option
        item.answered_at = timezone.now()
        item.time_taken = time_taken
        item.save(update_fields=["selected_option", "answered_at", "time_taken"])
        # Tutor mode: reveal correctness immediately (marks still settle at submit).
        if self.mode == Exam.FeedbackMode.TUTOR and selected_option is not None:
            return item, selected_option.is_correct
        return item, None

    @transaction.atomic
    def submit(self):
        """Grade the frozen paper, applying the exam's scoring rule.

        Answered, topic-tagged items also feed SkillMastery — exam
        evidence is knowledge evidence (same signal as practice)."""
        from progress.services import update_mastery

        if self.status != self.Status.IN_PROGRESS:
            raise ValidationError({"attempt": "This attempt is not in progress."})
        total = Decimal("0")
        for item in self.paper.select_related("question", "selected_option"):
            if item.selected_option_id is None:
                item.is_correct = None
                item.marks_awarded = Decimal("0")
            elif item.selected_option.is_correct:
                item.is_correct = True
                item.marks_awarded = item.marks
            else:
                item.is_correct = False
                if self.exam.scoring_rule == Exam.ScoringRule.PARTIAL_NEGATIVE:
                    item.marks_awarded = -item.marks * self.exam.negative_fraction
                else:
                    item.marks_awarded = Decimal("0")
            item.save(update_fields=["is_correct", "marks_awarded"])
            total += item.marks_awarded
            if item.is_correct is not None and item.question.topic_id:
                update_mastery(
                    user=self.user,
                    topic_id=item.question.topic_id,
                    is_correct=item.is_correct,
                )
        self.raw_score = total
        self.status = self.Status.COMPLETED
        self.submitted_at = timezone.now()
        self.save(update_fields=["raw_score", "status", "submitted_at", "updated_at"])
        return self


class AttemptQuestion(models.Model):
    """One frozen question on one attempt's paper.

    Marks and option order are snapshotted at start — editing the exam or
    the question never changes an in-flight or completed paper.
    """

    attempt = models.ForeignKey(
        ExamAttempt, on_delete=models.CASCADE, related_name="paper"
    )
    question = models.ForeignKey(
        Question, on_delete=models.PROTECT, related_name="attempt_questions"
    )
    section = models.ForeignKey(
        ExamSection, on_delete=models.SET_NULL, null=True, related_name="paper_items"
    )
    slot = models.PositiveSmallIntegerField()
    marks = models.DecimalField(max_digits=6, decimal_places=2)
    shuffled_option_ids = models.JSONField(
        default=list, help_text="Frozen display order of option IDs."
    )
    selected_option = models.ForeignKey(
        AnswerOption,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="attempt_answers",
    )
    is_correct = models.BooleanField(null=True, blank=True, default=None)
    marks_awarded = models.DecimalField(
        max_digits=6, decimal_places=2, null=True, blank=True
    )
    answered_at = models.DateTimeField(null=True, blank=True)
    time_taken = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["slot"]
        unique_together = [("attempt", "slot")]
        verbose_name = "attempt question"
        verbose_name_plural = "attempt questions"

    def __str__(self):
        return f"{self.attempt} slot {self.slot}: {self.question}"
