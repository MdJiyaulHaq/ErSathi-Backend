"""Question bank with typed questions, vignette stems, and a two-gate
review workflow.

Only questions that pass BOTH verification gates (content review, then
editorial review) reach `status=published` — every consumer that draws
questions for practice or exams filters on published.

Questions are immutable once answered: edits create a new row linked via
`supersedes`, so past attempts always match what the student actually saw.
"""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from taxonomy.models import Chapter, Topic


class QuestionStem(models.Model):
    """A shared case/vignette that can spawn multiple questions.

    Used heavily in medical prep ("a patient presents with…"), optional
    everywhere else. Domain-agnostic by construction — it is just text.
    """

    title = models.CharField(_("title"), max_length=200)
    content = models.TextField(_("content"))
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="question_stems",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("question stem")
        verbose_name_plural = _("question stems")
        ordering = ["-created_at"]

    def __str__(self):
        return self.title


class Question(models.Model):
    class QuestionType(models.TextChoices):
        SINGLE_BEST_ANSWER = "single_best_answer", _("Single best answer")
        TRUE_FALSE = "true_false", _("True / False")
        # Reserved for activation — the column exists so adding these is
        # data, not a migration:
        MULTI_SELECT = "multi_select", _("Multiple select")
        MATCH = "match", _("Matching")
        ORDERING = "ordering", _("Ordering")
        NUMERIC = "numeric", _("Numeric entry")
        FILL_BLANK = "fill_blank", _("Fill in the blank")

    class Difficulty(models.TextChoices):
        EASY = "easy", _("Easy")
        MEDIUM = "medium", _("Medium")
        HARD = "hard", _("Hard")

    class Status(models.TextChoices):
        DRAFT = "draft", _("Draft")
        IN_REVIEW_1 = "in_review_1", _("Content review")
        IN_REVIEW_2 = "in_review_2", _("Editorial review")
        PUBLISHED = "published", _("Published")
        RETIRED = "retired", _("Retired")

    REVIEW_STEPS = 2

    question_type = models.CharField(
        _("question type"),
        max_length=32,
        choices=QuestionType.choices,
        default=QuestionType.SINGLE_BEST_ANSWER,
        db_index=True,
    )
    stem = models.ForeignKey(
        QuestionStem,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="questions",
        verbose_name=_("shared stem"),
    )
    chapter = models.ForeignKey(
        Chapter, on_delete=models.CASCADE, related_name="questions"
    )
    topic = models.ForeignKey(
        Topic,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="questions",
        help_text=_("Optional finer targeting — draw rules prefer topics."),
    )
    text = models.TextField(_("text"), help_text=_("The main question body."))
    explanation = models.TextField(
        _("explanation"),
        blank=True,
        help_text=_("Shown after attempting the question."),
    )
    marks = models.PositiveSmallIntegerField(
        _("marks"),
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(100)],
        help_text=_("IOE mixes 1- and 2-mark questions; per-exam overrides win."),
    )
    difficulty = models.CharField(
        _("difficulty"),
        max_length=10,
        choices=Difficulty.choices,
        default=Difficulty.MEDIUM,
        db_index=True,
    )
    difficulty_score = models.FloatField(
        _("difficulty score"),
        null=True,
        blank=True,
        editable=False,
        help_text=_("Calibrated later from response data (IRT hook)."),
    )
    status = models.CharField(
        _("status"),
        max_length=15,
        choices=Status.choices,
        default=Status.DRAFT,
        db_index=True,
    )
    supersedes = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="superseded_by",
        editable=False,
        help_text=_("Newer version of this question, if it was edited post-use."),
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="created_questions",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("question")
        verbose_name_plural = _("questions")
        indexes = [
            models.Index(fields=["chapter", "status"]),
            models.Index(fields=["topic", "status"]),
            models.Index(fields=["status", "difficulty"]),
        ]

    def __str__(self):
        snippet = f"{self.text[:50]}..." if len(self.text) > 50 else self.text
        return f"[{self.get_question_type_display()}] {snippet}"

    # ------------------------------------------------------------------
    # Two-gate review workflow.  These methods are the ONLY sanctioned way
    # to transition status — every caller (API, admin) goes through them
    # so the review log stays complete.
    # ------------------------------------------------------------------

    def submit_for_review(self):
        """Draft -> content review (gate 1)."""
        if self.status != self.Status.DRAFT:
            raise ValidationError(
                {"status": _("Only draft questions can be submitted for review.")}
            )
        self.status = self.Status.IN_REVIEW_1
        self.save(update_fields=["status", "updated_at"])

    def record_review(self, *, reviewer, step, decision, comment=""):
        """Record one gate decision and transition status.

        Guards: sequential steps, reviewer != author, gate-2 reviewer !=
        gate-1 reviewer, rejections require a comment.
        """
        if reviewer == self.created_by:
            raise ValidationError(
                {"reviewer": _("The author cannot review their own question.")}
            )
        if not comment.strip() and decision == QuestionReview.Decision.REJECTED:
            raise ValidationError(
                {"comment": _("A comment is required when rejecting.")}
            )

        if step == 1:
            if self.status != self.Status.IN_REVIEW_1:
                raise ValidationError(
                    {"step": _("Gate 1 review requires the question to be "
                               "in content review.")}
                )
        elif step == self.REVIEW_STEPS:
            if self.status != self.Status.IN_REVIEW_2:
                raise ValidationError(
                    {"step": _("Gate 2 review requires the question to have "
                               "passed content review first.")}
                )
            step1 = self.reviews.filter(step=1).order_by("-created_at").first()
            if step1 and step1.reviewer == reviewer:
                raise ValidationError(
                    {"reviewer": _("Each gate needs a different reviewer "
                                   "(separation of duties).")}
                )
        else:
            raise ValidationError({"step": _("Invalid review step.")})

        review = QuestionReview.objects.create(
            question=self,
            step=step,
            reviewer=reviewer,
            decision=decision,
            comment=comment,
        )

        if decision == QuestionReview.Decision.APPROVED:
            if step == 1:
                self.status = self.Status.IN_REVIEW_2
            else:
                self.status = self.Status.PUBLISHED
        else:
            # Rejected at any gate: back to the author with the comment.
            self.status = self.Status.DRAFT
        self.save(update_fields=["status", "updated_at"])
        return review


class AnswerOption(models.Model):
    question = models.ForeignKey(
        Question, on_delete=models.CASCADE, related_name="options"
    )
    text = models.CharField(_("text"), max_length=200)
    is_correct = models.BooleanField(_("is correct"), default=False)
    position = models.PositiveSmallIntegerField(
        _("position"), default=0, help_text=_("Display order within the question.")
    )
    shuffle = models.BooleanField(
        _("shuffle"),
        default=True,
        help_text=_("Disable for options like 'All of the above' that must "
                    "keep their position."),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["position", "id"]
        verbose_name = _("answer option")
        verbose_name_plural = _("answer options")

    def __str__(self):
        return f"{self.text} ({'Correct' if self.is_correct else 'Incorrect'})"


class QuestionReview(models.Model):
    """Append-only audit log for the two-gate verification workflow."""

    class Decision(models.TextChoices):
        APPROVED = "approved", _("Approved")
        REJECTED = "rejected", _("Rejected")

    question = models.ForeignKey(
        Question, on_delete=models.CASCADE, related_name="reviews"
    )
    step = models.PositiveSmallIntegerField(
        _("gate"),
        choices=[(1, _("Gate 1: content review")), (2, _("Gate 2: editorial review"))],
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="question_reviews",
    )
    decision = models.CharField(
        _("decision"), max_length=10, choices=Decision.choices
    )
    comment = models.TextField(_("comment"), blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("question review")
        verbose_name_plural = _("question reviews")
        indexes = [models.Index(fields=["question", "step"])]

    def __str__(self):
        return f"Q#{self.question_id} gate {self.step}: {self.decision}"
