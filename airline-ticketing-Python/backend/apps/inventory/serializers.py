from __future__ import annotations

from rest_framework import serializers


class CreateHoldRequestSerializer(serializers.Serializer):
    offer_id = serializers.CharField(max_length=64)


class ReleaseHoldRequestSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=128, required=False, allow_blank=False)
