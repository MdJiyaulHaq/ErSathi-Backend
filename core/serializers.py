from rest_framework import serializers

from .models import Notification, StudentProfile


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

    class Meta:
        model = StudentProfile
        fields = [
            "id",
            "user_id",
            "first_name",
            "last_name",
            "university",
            "program",
            "phone",
            "bio",
            "date_of_birth",
        ]
