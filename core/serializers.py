from djoser.serializers import UserSerializer as DjoserUserSerializer
from rest_framework import serializers

from .models import Notification, StudentProfile


class CurrentUserSerializer(DjoserUserSerializer):
    """/auth/users/me/ payload — adds name fields the UI greets with."""

    class Meta(DjoserUserSerializer.Meta):
        fields = DjoserUserSerializer.Meta.fields + ("first_name", "last_name")


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = [
            "id",
            "type",
            "message",
            "link",
            "is_read",
            "created_at",
            "read_at",
        ]
        # Notifications are produced by the system — clients only read
        # and mark-as-read (via dedicated actions, never direct writes).
        read_only_fields = fields


class StudentProfileSerializer(serializers.ModelSerializer):
    user_id = serializers.IntegerField(read_only=True)
    program_name = serializers.CharField(source="program.name", read_only=True)
    field_name = serializers.CharField(
        source="program.field.name", read_only=True
    )

    class Meta:
        model = StudentProfile
        fields = [
            "id",
            "user_id",
            "first_name",
            "last_name",
            "university",
            "program",
            "program_name",
            "field_name",
            "show_feedback_immediately",
            "practice_question_count",
            "phone",
            "bio",
            "date_of_birth",
            "avatar",
        ]
