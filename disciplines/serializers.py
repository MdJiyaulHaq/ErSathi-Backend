from rest_framework import serializers

from disciplines.models import Discipline


class DisciplineSerializer(serializers.ModelSerializer):
    class Meta:
        model = Discipline
        fields = ["id", "name", "slug", "description"]
        read_only_fields = ["slug"]

        extra_kwargs = {
            "name": {
                "error_messages": {
                    "blank": "Discipline name cannot be blank.",
                    "required": "Discipline name is required.",
                }
            },
        }
