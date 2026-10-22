import re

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
    # Declared explicitly so model validators don't run before
    # normalize-then-validate in validate_phone (auto-fields get the
    # model's validators copied and would reject raw input first).
    phone = serializers.CharField(required=False, allow_blank=True)

    def validate_phone(self, value: str) -> str:
        """Normalize common formats to E.164, then validate.

        Accepts: 9841000001 (bare NP mobile), 00977..., +977..., and
        numbers with spaces/dashes. Bare 98/97-prefixed 10-digit
        numbers are treated as Nepal mobiles (primary user base).
        """
        digits = re.sub(r"[\s\-()]", "", value)
        if not digits:
            return ""  # blank=True — clearing the phone is valid
        if digits.startswith("00"):
            digits = "+" + digits[2:]
        elif digits.startswith("+"):
            pass
        elif len(digits) == 10 and digits[:2] in ("98", "97"):
            digits = "+977" + digits
        else:
            digits = "+" + digits
        if not re.fullmatch(r"\+[1-9]\d{7,14}", digits):
            raise serializers.ValidationError(
                "Enter the phone number in international format "
                "(+XXXXXXXXXXXXXXX)."
            )
        return digits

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
