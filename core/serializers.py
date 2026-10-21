from rest_framework import serializers

from .models import StudentProfile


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
