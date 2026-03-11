from __future__ import annotations

from rest_framework import serializers

from apps.pricing.models import PricingModelArtifact


class PricingModelArtifactSerializer(serializers.ModelSerializer):
    class Meta:
        model = PricingModelArtifact
        fields = [
            "id",
            "model_key",
            "version",
            "algorithm",
            "status",
            "is_active",
            "artifact_path",
            "dataset_path",
            "metrics",
            "training_summary",
            "feature_columns",
            "trained_at",
            "activated_at",
            "last_loaded_at",
            "notes",
            "created_at",
            "updated_at",
        ]


class TrainPricingModelRequestSerializer(serializers.Serializer):
    days_ahead = serializers.IntegerField(required=False, min_value=7, max_value=180, default=45)
    samples_per_instance = serializers.IntegerField(required=False, min_value=4, max_value=120, default=24)
    activate = serializers.BooleanField(required=False, default=True)
    include_order_history = serializers.BooleanField(required=False, default=True)
    ensure_future_instances = serializers.BooleanField(required=False, default=True)
    random_seed = serializers.IntegerField(required=False, default=42)
    notes = serializers.CharField(required=False, allow_blank=True, max_length=500)


class PricingPreviewRequestSerializer(serializers.Serializer):
    flight_instance_id = serializers.IntegerField()
    cabin_class = serializers.CharField(max_length=32)
    adult_count = serializers.IntegerField(required=False, min_value=1, default=1)
    child_count = serializers.IntegerField(required=False, min_value=0, default=0)
    infant_count = serializers.IntegerField(required=False, min_value=0, default=0)
    checked_baggage_pieces = serializers.IntegerField(required=False, min_value=0, default=0)
    include_seat_selection = serializers.BooleanField(required=False, default=False)
