from rest_framework import serializers

from gamification.models import Badge, Leaderboard, Point, Streak, UserBadge


class BadgeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Badge
        fields = ["id", "name", "description", "icon", "created_by", "active"]
        read_only_fields = ["created_by"]
        extra_kwargs = {
            "name": {"required": True},
            "description": {"required": True},
            "icon": {"required": True},
            "active": {"required": True},
        }


class UserBadgeSerializer(serializers.ModelSerializer):
    badge_name = serializers.CharField(source="badge.name", read_only=True)
    badge_description = serializers.CharField(
        source="badge.description", read_only=True
    )
    badge_icon = serializers.ImageField(source="badge.icon", read_only=True)

    class Meta:
        model = UserBadge
        fields = [
            "id",
            "user",
            "badge",
            "badge_name",
            "badge_description",
            "badge_icon",
            "awarded_at",
            "active",
        ]
        read_only_fields = ["awarded_at"]
        extra_kwargs = {
            # writable for staff (award-to-others); defaults to request.user
            "user": {"required": False},
            "badge": {"required": True},
            "active": {"required": True},
        }


class PointSerializer(serializers.ModelSerializer):
    class Meta:
        model = Point
        fields = [
            "id",
            "user",
            "value",
            "reason",
            "type",
            "content_type",
            "object_id",
            "created_at",
        ]
        read_only_fields = ["user", "created_at"]
        extra_kwargs = {
            # writable for staff (award-to-others); defaults to request.user
            "user": {"required": False},
            # value/type carry model defaults — required=True would make
            # DRF assert; the defaults cover omission.
            "reason": {"required": True},
        }


class LeaderboardSerializer(serializers.ModelSerializer):
    user_name = serializers.SerializerMethodField()
    avatar_url = serializers.SerializerMethodField()

    class Meta:
        model = Leaderboard
        fields = [
            "id",
            "user",
            "user_name",
            "avatar_url",
            "period",
            "period_key",
            "total_points",
            "last_updated",
        ]

    def get_user_name(self, obj):
        return obj.user.get_full_name() or obj.user.username

    def get_avatar_url(self, obj):
        avatar = getattr(
            getattr(obj.user, "student_profile", None), "avatar", None
        )
        if not avatar or not avatar.name:
            return None
        request = self.context.get("request")
        return (
            request.build_absolute_uri(avatar.url) if request else avatar.url
        )


class StreakSerializer(serializers.ModelSerializer):
    class Meta:
        model = Streak
        fields = ["id", "user", "current_count", "longest_count", "last_active_date"]
        read_only_fields = fields
