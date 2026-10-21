from rest_framework import serializers

from .models import Exam, ExamAttempt


class ExamSerializer(serializers.ModelSerializer):
    class Meta:
        model = Exam
        fields = [
            "id",
            "title",
            "description",
            "subject",
            "exam_type",
            "created_by",
            "duration",
            "passing_score",
        ]
        read_only_fields = ["created_at", "created_by", "start_date", "end_date"]
        extra_kwargs = {
            "title": {"required": True},
            "description": {"required": False},
            "subject": {"required": True},
            "duration": {"required": True},
            "passing_score": {"required": True},
        }
        # `title` already enforces model-level uniqueness — a (title, subject)
        # UniqueTogetherValidator would be redundant and misleading.


class ExamAttemptSerializer(serializers.ModelSerializer):
    exam = ExamSerializer(read_only=True)
    student = serializers.StringRelatedField(read_only=True)

    class Meta:
        model = ExamAttempt
        fields = ["id", "student", "exam", "start_time", "end_time", "score", "status"]
        # score/status are server-controlled — students must not self-grade.
        read_only_fields = [
            "student",
            "exam",
            "start_time",
            "end_time",
            "score",
            "status",
        ]
