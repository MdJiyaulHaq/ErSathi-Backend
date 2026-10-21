from rest_framework import serializers

from progress.models import ChapterProgress, QuestionAttempt


class ChapterProgressSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChapterProgress
        fields = [
            "id",
            "student",
            "chapter",
            "completion_percentage",
            "start_date",
            "completion_date",
            "last_accessed",
        ]
        read_only_fields = ["student", "start_date", "completion_date", "last_accessed"]


class QuestionAttemptSerializer(serializers.ModelSerializer):
    class Meta:
        model = QuestionAttempt
        fields = [
            "id",
            "student",
            "question",
            "selected_answer",
            "is_correct",
            "answered_at",
            "time_taken",
        ]
        # is_correct is computed server-side — never trust the client.
        read_only_fields = ["student", "is_correct", "answered_at"]

    def validate(self, data):
        question = data.get("question")
        selected = data.get("selected_answer")
        if question and selected and selected.question_id != question.pk:
            raise serializers.ValidationError(
                {"selected_answer": "Option does not belong to this question."}
            )
        return data

    def create(self, validated_data):
        selected = validated_data.get("selected_answer")
        validated_data["is_correct"] = bool(selected and selected.is_correct)
        return super().create(validated_data)
