from __future__ import annotations

from rest_framework import serializers

from apps.supply.models import CabinClass


class OfferQuoteRequestSerializer(serializers.Serializer):
    flight_instance_id = serializers.IntegerField(min_value=1)
    cabin_class = serializers.ChoiceField(choices=CabinClass.choices, default=CabinClass.ECONOMY)
    adult_count = serializers.IntegerField(min_value=1, max_value=9, default=1)
    child_count = serializers.IntegerField(min_value=0, max_value=8, default=0)
    infant_count = serializers.IntegerField(min_value=0, max_value=4, default=0)
    checked_baggage_pieces = serializers.IntegerField(min_value=0, max_value=9, default=0)
    include_seat_selection = serializers.BooleanField(default=False)

    def validate(self, attrs):
        adult_count = attrs.get("adult_count", 0)
        child_count = attrs.get("child_count", 0)
        infant_count = attrs.get("infant_count", 0)
        total_travelers = adult_count + child_count
        if total_travelers <= 0:
            raise serializers.ValidationError("at least one seated traveler is required")
        if infant_count > adult_count:
            raise serializers.ValidationError("infants cannot exceed adult_count")
        return attrs
