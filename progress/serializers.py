from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from progress.models import (
    ChapterProgress,
    PracticeSession,
    QuestionAttempt,
    ReviewCard,
    SkillMastery,
    StudyGoal,
)
from progress.services import record_practice_answer


class ChapterProgressSerializer(serializers.ModelSerializer):
    chapter_title = serializers.CharField(source="chapter.title", read_only=True)
    chapter_number = serializers.IntegerField(
        source="chapter.chapter_number", read_only=True
    )
    subject_name = serializers.CharField(source="chapter.subject.name", read_only=True)

    class Meta:
        model = ChapterProgress
        fields = [
            "id",
            "user",
            "chapter",
            "chapter_title",
            "chapter_number",
            "subject_name",
            "completion_percentage",
            "start_date",
            "completion_date",
            "last_accessed",
        ]
        read_only_fields = ["user", "start_date", "completion_date", "last_accessed"]


class QuestionAttemptSerializer(serializers.ModelSerializer):
    # The question payload no longer carries is_correct — the UI learns
    # the right answer only after a graded attempt.
    correct_option = serializers.SerializerMethodField()

    class Meta:
        model = QuestionAttempt
        fields = [
            "id",
            "session",
            "user",
            "question",
            "selected_answer",
            "is_correct",
            "correct_option",
            "source",
            "answered_at",
            "time_taken",
        ]
        # is_correct is computed server-side — never trust the client.
        read_only_fields = ["user", "is_correct", "source", "answered_at"]

    def get_correct_option(self, obj) -> int | None:
        # obj.question.options is prefetched — iterate the cached set
        # rather than .filter(), which would re-query per row.
        option = next((o for o in obj.question.options.all() if o.is_correct), None)
        return option.id if option else None

    def validate(self, data):
        question = data.get("question")
        selected = data.get("selected_answer")
        if question and selected and selected.question_id != question.pk:
            raise serializers.ValidationError(
                {"selected_answer": "Option does not belong to this question."}
            )
        return data

    def create(self, validated_data):
        # The service is the single entry point: it also schedules the
        # review card and updates skill mastery atomically.
        request = self.context.get("request")
        user = validated_data.pop("user", None) or request.user
        try:
            return record_practice_answer(
                user=user,
                session=validated_data.pop("session", None),
                question=validated_data["question"],
                selected_answer=validated_data.get("selected_answer"),
                time_taken=validated_data.get("time_taken"),
            )
        except DjangoValidationError as exc:
            # Service/domain errors (e.g. answering a finished session)
            # must surface as 400, not 500.
            raise serializers.ValidationError(exc.message_dict) from exc


class SkillMasterySerializer(serializers.ModelSerializer):
    topic_name = serializers.CharField(source="topic.name", read_only=True)

    class Meta:
        model = SkillMastery
        fields = [
            "id",
            "topic",
            "topic_name",
            "level",
            "mastery_points",
            "questions_attempted",
            "questions_correct",
            "last_reviewed_at",
        ]
        read_only_fields = fields


class ReviewCardSerializer(serializers.ModelSerializer):
    question_text = serializers.CharField(source="question.text", read_only=True)

    class Meta:
        model = ReviewCard
        fields = [
            "id",
            "question",
            "question_text",
            "due_at",
            "interval_days",
            "ease_factor",
            "reps",
            "lapses",
        ]
        read_only_fields = fields


class StudyGoalSerializer(serializers.ModelSerializer):
    class Meta:
        model = StudyGoal
        fields = [
            "id",
            "user",
            "daily_question_target",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["user", "created_at", "updated_at"]


class PracticeSessionSerializer(serializers.ModelSerializer):
    """Scope fields are set at creation; scorecard fields derive from
    the linked attempts — answers are the source of truth."""

    answered_count = serializers.SerializerMethodField()
    correct_count = serializers.SerializerMethodField()
    subject_label = serializers.SerializerMethodField()
    chapter_label = serializers.SerializerMethodField()

    class Meta:
        model = PracticeSession
        fields = [
            "id",
            "user",
            "subject",
            "chapter",
            "topic",
            "subject_label",
            "chapter_label",
            "difficulty",
            "question_count",
            "feedback_immediately",
            "status",
            "answered_count",
            "correct_count",
            "started_at",
            "completed_at",
        ]
        read_only_fields = [
            "user",
            "feedback_immediately",
            "status",
            "started_at",
            "completed_at",
        ]

    def get_answered_count(self, obj) -> int:
        return obj.attempts.count()

    def get_correct_count(self, obj) -> int:
        return sum(1 for attempt in obj.attempts.all() if attempt.is_correct)

    # Scope labels resolved server-side — same role as
    # FlaggedItem.target_label; display code shouldn't join tables.
    def get_subject_label(self, obj) -> str | None:
        return f"Subject: {obj.subject.name}" if obj.subject_id else None

    def get_chapter_label(self, obj) -> str | None:
        if not obj.chapter_id:
            return None
        return f"Chapter {obj.chapter.chapter_number}: {obj.chapter.title}"
