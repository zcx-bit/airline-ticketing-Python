from __future__ import annotations

from decimal import Decimal

from rest_framework import serializers

from apps.journey.models import BaggagePurchase, CheckinRecord, SeatAssignment


class SeatSelectionRequestSerializer(serializers.Serializer):
    order_passenger_id = serializers.IntegerField(min_value=1)
    seat_layout_id = serializers.IntegerField(min_value=1)


class SeatReleaseRequestSerializer(serializers.Serializer):
    order_passenger_id = serializers.IntegerField(min_value=1)
    reason = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")


class BaggageQuoteRequestSerializer(serializers.Serializer):
    order_passenger_id = serializers.IntegerField(min_value=1)
    pieces = serializers.IntegerField(min_value=1, max_value=8)
    total_weight_kg = serializers.DecimalField(max_digits=8, decimal_places=2, min_value=Decimal("0"), required=False, default=Decimal("0"))


class BaggagePurchaseRequestSerializer(BaggageQuoteRequestSerializer):
    note = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")


class CheckinEligibilityRequestSerializer(serializers.Serializer):
    order_passenger_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        required=False,
        allow_empty=True,
    )


class CheckinSubmitRequestSerializer(CheckinEligibilityRequestSerializer):
    channel = serializers.CharField(max_length=32, required=False, allow_blank=False, default="ONLINE")


class SeatAssignmentSerializer(serializers.ModelSerializer):
    seat_display = serializers.SerializerMethodField()
    passenger_name = serializers.CharField(source="order_passenger.name", read_only=True)
    order_no = serializers.CharField(source="order.order_no", read_only=True)

    class Meta:
        model = SeatAssignment
        fields = [
            "id",
            "order_no",
            "order_ticket",
            "order_passenger",
            "passenger_name",
            "seat_layout",
            "seat_display",
            "status",
            "source",
            "fee_amount",
            "currency",
            "is_auto_assigned",
            "note",
            "assigned_at",
            "released_at",
            "release_reason",
        ]

    def get_seat_display(self, obj: SeatAssignment) -> str:
        return f"{obj.seat_layout.row_number}{obj.seat_layout.seat_letter}"


class BaggagePurchaseSerializer(serializers.ModelSerializer):
    passenger_name = serializers.CharField(source="order_passenger.name", read_only=True)
    order_no = serializers.CharField(source="order.order_no", read_only=True)

    class Meta:
        model = BaggagePurchase
        fields = [
            "id",
            "order_no",
            "order_passenger",
            "passenger_name",
            "pieces",
            "total_weight_kg",
            "status",
            "amount",
            "currency",
            "baggage_payload",
            "purchased_at",
            "voided_at",
            "void_reason",
        ]


class CheckinRecordSerializer(serializers.ModelSerializer):
    passenger_name = serializers.CharField(source="order_passenger.name", read_only=True)
    order_no = serializers.CharField(source="order.order_no", read_only=True)
    seat_display = serializers.SerializerMethodField()

    class Meta:
        model = CheckinRecord
        fields = [
            "id",
            "order_no",
            "order_ticket",
            "order_passenger",
            "passenger_name",
            "seat_assignment",
            "seat_display",
            "status",
            "boarding_pass_no",
            "boarding_pass_payload",
            "channel",
            "checked_in_at",
        ]

    def get_seat_display(self, obj: CheckinRecord) -> str:
        if obj.seat_assignment_id:
            return f"{obj.seat_assignment.seat_layout.row_number}{obj.seat_assignment.seat_layout.seat_letter}"
        payload = obj.boarding_pass_payload or {}
        return payload.get("seat") or ""
