import re
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone
from djoser.serializers import UserSerializer as DjoserUserSerializer
from rest_framework import serializers
from rest_framework_simplejwt.serializers import (
    TokenObtainPairSerializer as JwtObtainPairSerializer,
)

from .models import Notification, RoleApplication, StudentProfile

#: Window after soft-delete during which signing back in restores
#: the account untouched. Past it, the purge job may anonymize.
DELETION_GRACE = timedelta(days=30)


class CurrentUserSerializer(DjoserUserSerializer):
    """/auth/users/me/ payload — adds name fields the UI greets with
    plus needs_onboarding so the client can nudge skippers to pick a
    program without a second request."""

    needs_onboarding = serializers.SerializerMethodField()

    class Meta(DjoserUserSerializer.Meta):
        fields = DjoserUserSerializer.Meta.fields + (
            "first_name",
            "last_name",
            "needs_onboarding",
        )

    def get_needs_onboarding(self, user) -> bool:
        return not hasattr(user, "student_profile")


class TokenObtainPairSerializer(JwtObtainPairSerializer):
    """Restore a soft-deleted account on successful sign-in.

    authenticate() rejects inactive users before we can check the
    deletion marker, so verify the password first: inside the grace
    window, reactivate + clear deleted_at, then the normal flow
    issues tokens. Past it, the usual "no active account" error.
    """

    def validate(self, attrs):
        user = (
            get_user_model()
            .objects.filter(username=attrs.get(self.username_field))
            .select_related("student_profile")
            .first()
        )
        profile = getattr(user, "student_profile", None) if user else None
        if (
            user
            and not user.is_active
            and profile
            and profile.deleted_at
            and user.check_password(attrs.get("password", ""))
            and timezone.now() - profile.deleted_at <= DELETION_GRACE
        ):
            user.is_active = True
            profile.deleted_at = None
            user.save(update_fields=["is_active"])
            profile.save(update_fields=["deleted_at"])
        return super().validate(attrs)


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


class DashboardStreakSerializer(serializers.Serializer):
    current_count = serializers.IntegerField()
    longest_count = serializers.IntegerField()
    last_active_date = serializers.DateField(allow_null=True)


class DashboardTodaySerializer(serializers.Serializer):
    date = serializers.DateField()
    target = serializers.IntegerField()
    answered = serializers.IntegerField()
    correct = serializers.IntegerField()
    remaining = serializers.IntegerField()
    goal_met = serializers.BooleanField()
    is_active = serializers.BooleanField()


class DashboardLeaderSerializer(serializers.Serializer):
    user = serializers.UUIDField()
    user_name = serializers.CharField()
    avatar_url = serializers.CharField(allow_blank=True, allow_null=True)
    total_points = serializers.IntegerField()


class DashboardCourseSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    chapter = serializers.IntegerField()
    chapter_title = serializers.CharField()
    chapter_number = serializers.IntegerField()
    subject = serializers.IntegerField()
    subject_name = serializers.CharField()
    completion_percentage = serializers.IntegerField()
    last_accessed = serializers.DateTimeField()


class DashboardAllTimeSerializer(serializers.Serializer):
    total_points = serializers.IntegerField()


class DashboardProfileSerializer(serializers.Serializer):
    first_name = serializers.CharField()
    last_name = serializers.CharField()
    university = serializers.CharField()
    program_name = serializers.CharField()


class DashboardSummarySerializer(serializers.Serializer):
    streak = DashboardStreakSerializer()
    today = DashboardTodaySerializer()
    all_time = DashboardAllTimeSerializer()
    weekly_rank = serializers.IntegerField(allow_null=True)
    weekly_leaders = DashboardLeaderSerializer(many=True)
    courses = DashboardCourseSerializer(many=True)
    profile = DashboardProfileSerializer()


class StudentProfileSerializer(serializers.ModelSerializer):
    user_id = serializers.IntegerField(read_only=True)
    program_name = serializers.CharField(source="program.name", read_only=True)
    field_name = serializers.CharField(source="program.field.name", read_only=True)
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
                "Enter the phone number in international format " "(+XXXXXXXXXXXXXXX)."
            )
        return digits

    class Meta:
        model = StudentProfile
        fields = [
            "id",
            "user_id",
            "deleted_at",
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


class RoleApplicationSerializer(serializers.ModelSerializer):
    """Role request payload — creation routes through
    ``RoleApplication.apply()`` so the instant-grant rules live on the
    model (shared with the admin's on-behalf creation path).

    Decisions are staff-only and go through the admin — this serializer
    never writes status/decision fields.
    """

    decided_by_name = serializers.CharField(
        source="decided_by.username", read_only=True, default=""
    )

    class Meta:
        model = RoleApplication
        fields = [
            "id",
            "target_role",
            "motivation",
            "status",
            "decision_note",
            "decided_by_name",
            "decided_at",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "status",
            "decision_note",
            "decided_by_name",
            "decided_at",
            "created_at",
        ]

    def create(self, validated_data):
        try:
            return RoleApplication.apply(
                user=self.context["request"].user,
                target_role=validated_data["target_role"],
                motivation=validated_data.get("motivation", ""),
            )
        except DjangoValidationError as exc:
            # apply() raises Django's ValidationError (admin/call-site
            # neutral) — re-raise as DRF's so the API returns 400.
            raise serializers.ValidationError(
                getattr(exc, "message_dict", {"detail": exc.messages})
            )
