from __future__ import annotations

from rest_framework import serializers

from apps.ops.models import OpsUser


class OpsLoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=64)
    password = serializers.CharField(max_length=128)


class OpsUserSerializer(serializers.ModelSerializer):
    role_display = serializers.CharField(source="get_role_display", read_only=True)

    class Meta:
        model = OpsUser
        fields = [
            "id",
            "username",
            "display_name",
            "role",
            "role_display",
            "is_active",
            "last_login_at",
            "created_at",
            "updated_at",
        ]
