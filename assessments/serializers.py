from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from .models import Exam, ExamAttempt, ExamSection, SectionItem, SectionPool


class SectionItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = SectionItem
        fields = ["id", "question", "position", "marks_override"]


class SectionPoolSerializer(serializers.ModelSerializer):
    class Meta:
        model = SectionPool
        fields = [
            "id",
            "chapters",
            "topics",
            "difficulty",
            "question_type",
            "draw_count",
            "marks_per_question",
        ]


class ExamSectionSerializer(serializers.ModelSerializer):
    items = SectionItemSerializer(many=True, read_only=True)
    pools = SectionPoolSerializer(many=True, read_only=True)

    class Meta:
        model = ExamSection
        fields = [
            "id",
            "exam",
            "title",
            "instructions",
            "position",
            "kind",
            "shuffle_questions",
            "items",
            "pools",
        ]
        read_only_fields = ["exam"]


class ExamSerializer(serializers.ModelSerializer):
    sections = ExamSectionSerializer(many=True, read_only=True)
    is_open = serializers.BooleanField(read_only=True)

    class Meta:
        model = Exam
        fields = [
            "id",
            "title",
            "description",
            "exam_type",
            "program",
            "duration",
            "pass_score",
            "scoring_rule",
            "negative_fraction",
            "feedback_mode",
            "shuffle_options",
            "max_attempts",
            "opens_at",
            "closes_at",
            "sections",
            "is_open",
            "created_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_by", "created_at", "updated_at"]


class PaperOptionSerializer(serializers.Serializer):
    """Answer options as the student sees them — NO correctness leak."""

    id = serializers.IntegerField()
    text = serializers.CharField()


class PaperQuestionSerializer(serializers.Serializer):
    """One frozen question on the paper, options in frozen display order."""

    slot = serializers.IntegerField()
    marks = serializers.DecimalField(max_digits=6, decimal_places=2)
    question_id = serializers.IntegerField()
    question_type = serializers.CharField(source="question.question_type")
    difficulty = serializers.CharField(source="question.difficulty")
    text = serializers.CharField(source="question.text")
    options = serializers.SerializerMethodField()
    selected_option = serializers.IntegerField(
        source="selected_option_id", allow_null=True
    )
    answered_at = serializers.DateTimeField(allow_null=True)
    time_taken = serializers.IntegerField(allow_null=True)
    # graded only — revealed after submit
    is_correct = serializers.BooleanField(allow_null=True)
    marks_awarded = serializers.DecimalField(
        max_digits=6, decimal_places=2, allow_null=True
    )
    correct_option = serializers.SerializerMethodField()
    explanation = serializers.SerializerMethodField()

    @extend_schema_field(PaperOptionSerializer(many=True))
    def get_options(self, item):
        by_id = {
            option["id"]: option
            for option in item.question.options.values("id", "text")
        }
        return [
            PaperOptionSerializer(by_id[option_id]).data
            for option_id in item.shuffled_option_ids
            if option_id in by_id
        ]

    def get_correct_option(self, item) -> int | None:
        """Correct option id — null while grading is hidden (timed mode
        pre-submit); revealed once is_correct is set (tutor per-answer)
        or once the attempt is completed (full review incl. skips)."""
        from .models import ExamAttempt

        if (
            item.is_correct is None
            and item.attempt.status != ExamAttempt.Status.COMPLETED
        ):
            return None
        return (
            item.question.options.filter(is_correct=True)
            .values_list("id", flat=True)
            .first()
        )

    def get_explanation(self, item) -> str | None:
        """Why the answer is right — hidden under the same rule as
        correct_option (timed pre-submit) so it can't leak grading."""
        from .models import ExamAttempt

        if (
            item.is_correct is None
            and item.attempt.status != ExamAttempt.Status.COMPLETED
        ):
            return None
        return item.question.explanation or None


class ExamAttemptSerializer(serializers.ModelSerializer):
    total_marks = serializers.ReadOnlyField()
    score_percentage = serializers.ReadOnlyField()
    paper = serializers.SerializerMethodField()

    class Meta:
        model = ExamAttempt
        fields = [
            "id",
            "attempt_no",
            "mode",
            "status",
            "started_at",
            "deadline",
            "submitted_at",
            "raw_score",
            "total_marks",
            "score_percentage",
            "paper",
        ]
        read_only_fields = fields

    @extend_schema_field(PaperQuestionSerializer(many=True))
    def get_paper(self, attempt):
        items = attempt.paper.select_related("question").prefetch_related(
            "question__options"
        )
        return PaperQuestionSerializer(items, many=True).data


class AnswerInputSerializer(serializers.Serializer):
    slot = serializers.IntegerField()
    selected_option = serializers.IntegerField(allow_null=True)
    time_taken = serializers.IntegerField(required=False, allow_null=True, min_value=0)
