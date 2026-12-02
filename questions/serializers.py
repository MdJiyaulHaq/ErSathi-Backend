from rest_framework import serializers

from core.permissions import is_privileged
from questions.models import AnswerOption, Question, QuestionReview, QuestionStem

MIN_OPTIONS = 2
MAX_OPTIONS = 8

SUPPORTED_TYPES = {
    Question.QuestionType.SINGLE_BEST_ANSWER,
    Question.QuestionType.TRUE_FALSE,
}


class QuestionStemSerializer(serializers.ModelSerializer):
    class Meta:
        model = QuestionStem
        fields = ["id", "title", "content", "created_by", "created_at", "updated_at"]
        read_only_fields = ["created_by", "created_at", "updated_at"]


class AnswerOptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = AnswerOption
        fields = ["id", "question", "text", "is_correct", "position", "shuffle"]
        read_only_fields = ["created_at", "updated_at"]
        extra_kwargs = {
            "question": {"required": True},
            "text": {"required": True},
            "is_correct": {"required": True},
        }


class NestedAnswerOptionSerializer(serializers.ModelSerializer):
    shuffle = serializers.BooleanField(required=False, default=True)

    class Meta:
        model = AnswerOption
        fields = ["text", "is_correct", "shuffle"]


class QuestionSerializer(serializers.ModelSerializer):
    options = AnswerOptionSerializer(many=True, read_only=True)
    # Review-queue context — a CM can't decide blind.
    chapter_number = serializers.IntegerField(
        source="chapter.chapter_number", read_only=True
    )
    chapter_title = serializers.CharField(source="chapter.title", read_only=True)
    created_by_username = serializers.CharField(
        source="created_by.username", read_only=True
    )

    class Meta:
        model = Question
        fields = [
            "id",
            "question_type",
            "stem",
            "chapter",
            "chapter_number",
            "chapter_title",
            "topic",
            "text",
            "explanation",
            "marks",
            "difficulty",
            "status",
            "supersedes",
            "created_by",
            "created_by_username",
            "options",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "question_type",
            "status",
            "supersedes",
            "created_by",
            "created_at",
            "updated_at",
        ]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        # Answers are server-side: only Content Managers/Admins
        # may see which option is correct.
        request = self.context.get("request")
        user = getattr(request, "user", None)
        is_reviewer = bool(user and is_privileged(user))
        if not is_reviewer:
            for option in data.get("options", []):
                option.pop("is_correct", None)
        return data


class QuestionCreateSerializer(serializers.ModelSerializer):
    answer_options = NestedAnswerOptionSerializer(many=True, write_only=True)
    options = AnswerOptionSerializer(many=True, read_only=True)

    class Meta:
        model = Question
        fields = [
            "id",
            "question_type",
            "stem",
            "chapter",
            "topic",
            "text",
            "explanation",
            "marks",
            "difficulty",
            "status",
            "answer_options",
            "options",
        ]
        read_only_fields = ["id", "status"]

    def validate(self, data):
        question_type = data.get(
            "question_type", Question.QuestionType.SINGLE_BEST_ANSWER
        )
        if question_type not in SUPPORTED_TYPES:
            raise serializers.ValidationError(
                {
                    "question_type": (
                        f"Question type '{question_type}' is reserved but not "
                        "yet supported."
                    )
                }
            )
        options = data.get("answer_options", [])
        if question_type == Question.QuestionType.TRUE_FALSE:
            if len(options) != 2:
                raise serializers.ValidationError(
                    "True/False questions need exactly two options."
                )
        elif not (MIN_OPTIONS <= len(options) <= MAX_OPTIONS):
            raise serializers.ValidationError(
                f"Between {MIN_OPTIONS} and {MAX_OPTIONS} answer options "
                "are required."
            )
        correct_count = sum(1 for opt in options if opt.get("is_correct"))
        if correct_count != 1:
            raise serializers.ValidationError(
                "Exactly one option must be marked as correct."
            )
        return data

    def create(self, validated_data):
        options_data = validated_data.pop("answer_options")
        request = self.context.get("request")
        question = Question.objects.create(created_by=request.user, **validated_data)
        for index, option_data in enumerate(options_data, start=1):
            AnswerOption.objects.create(
                question=question, position=index, **option_data
            )
        return question


class QuestionReviewSerializer(serializers.ModelSerializer):
    reviewer_username = serializers.CharField(
        source="reviewer.username", read_only=True
    )

    class Meta:
        model = QuestionReview
        fields = [
            "id",
            "question",
            "step",
            "reviewer",
            "reviewer_username",
            "decision",
            "comment",
            "created_at",
        ]
        read_only_fields = ["question", "step", "reviewer", "created_at"]
