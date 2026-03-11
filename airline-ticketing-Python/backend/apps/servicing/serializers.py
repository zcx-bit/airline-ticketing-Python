from __future__ import annotations

from rest_framework import serializers

from apps.servicing.models import FareRuleProfile, ServiceRecord


class FareRuleProfileSerializer(serializers.ModelSerializer):
    route_display = serializers.SerializerMethodField()

    class Meta:
        model = FareRuleProfile
        fields = [
            "id",
            "code",
            "name",
            "route",
            "route_display",
            "cabin_class",
            "active",
            "priority",
            "currency",
            "refund_allowed",
            "ancillary_refundable",
            "refund_fee_mode",
            "refund_fee_rate_before_48h",
            "refund_fee_rate_within_48h",
            "refund_flat_fee_before_48h",
            "refund_flat_fee_within_48h",
            "change_allowed",
            "allow_same_cabin_only",
            "change_fee_mode",
            "change_fee_before_24h",
            "change_fee_within_24h",
            "change_fee_rate_before_24h",
            "change_fee_rate_within_24h",
            "no_show_refund_allowed",
            "no_show_change_allowed",
            "no_show_refund_fee_rate",
            "no_show_change_fee",
            "notes",
            "created_at",
            "updated_at",
        ]

    def get_route_display(self, obj: FareRuleProfile):
        if obj.route_id is None:
            return "GLOBAL"
        return str(obj.route)


class RefundQuoteRequestSerializer(serializers.Serializer):
    passenger_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        required=False,
        allow_empty=False,
    )


class RefundSubmitRequestSerializer(RefundQuoteRequestSerializer):
    idempotency_key = serializers.CharField(max_length=64, required=False, allow_blank=False)


class ChangeQuoteRequestSerializer(serializers.Serializer):
    new_offer_id = serializers.CharField(max_length=64)


class ChangeSubmitRequestSerializer(serializers.Serializer):
    new_hold_id = serializers.CharField(max_length=64)
    idempotency_key = serializers.CharField(max_length=64, required=False, allow_blank=False)


class ServiceRecordSerializer(serializers.ModelSerializer):
    service_type_display = serializers.CharField(source="get_service_type_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    order_no = serializers.CharField(source="order.order_no", read_only=True)
    target_order_no = serializers.CharField(source="target_order.order_no", read_only=True)

    class Meta:
        model = ServiceRecord
        fields = [
            "id",
            "service_no",
            "service_type",
            "service_type_display",
            "status",
            "status_display",
            "order_no",
            "target_order_no",
            "currency",
            "passenger_count",
            "fee_amount",
            "fare_difference_amount",
            "additional_collection_amount",
            "refund_amount",
            "quote_payload",
            "request_payload",
            "result_payload",
            "completed_at",
            "created_at",
            "updated_at",
        ]
