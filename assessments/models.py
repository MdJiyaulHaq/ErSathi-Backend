from datetime import timedelta

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from core.models import User
from questions.models import AnswerOption, Question
from subjects.models import Subject


# assessments models
class Exam(models.Model):
    class ExamType(models.TextChoices):
        MOCK_TEST = "MOCK", "Mock Test"
        SUBJECT_TEST = "SUBJECT", "Subject Test"
        CHAPTER_QUIZ = "CHAPTER", "Chapter Quiz"
        PAST_PAPER = "PAST", "Past Paper"

    exam_type = models.CharField(
        max_length=10,
        choices=ExamType.choices,
        default=ExamType.MOCK_TEST,
        db_index=True,
        help_text="Select the category of the exam.",
    )
    title = models.CharField(max_length=200, unique=True)
    description = models.TextField(null=True, blank=True)
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="exams")
    duration = models.PositiveIntegerField(help_text="Duration in minutes")
    passing_score = models.PositiveIntegerField(
        default=50, validators=[MinValueValidator(50), MaxValueValidator(100)]
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="created_exams",
    )
    start_date = models.DateTimeField(null=True, blank=True)
    end_date = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if not self.start_date:
            self.start_date = timezone.now()
        if self.start_date and self.duration:
            self.end_date = self.start_date + timedelta(minutes=self.duration)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.get_exam_type_display()}: {self.title} ({self.subject})"


class ExamAttempt(models.Model):
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="exam_attempts"
    )
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name="attempts")
    start_time = models.DateTimeField(null=True, blank=True)
    end_time = models.DateTimeField(null=True, blank=True)
    score = models.PositiveIntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(100)]
    )

    class AttemptStatus(models.TextChoices):
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    status = models.CharField(
        max_length=15, choices=AttemptStatus.choices, default=AttemptStatus.IN_PROGRESS
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if not self.start_time:
            self.start_time = timezone.now()
        if not self.end_time and self.start_time:
            self.end_time = self.start_time + timedelta(minutes=self.exam.duration)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.student} - {self.exam} ({self.score})"
