from __future__ import annotations

from rest_framework import serializers

from apps.orders.models import Order, OrderPassenger, OrderTicket, PaymentRecord


class CreateOrderRequestSerializer(serializers.Serializer):
    hold_id = serializers.CharField(max_length=64)
    passenger_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=False,
    )
    contact_name = serializers.CharField(max_length=64)
    contact_mobile = serializers.CharField(max_length=32)
    idempotency_key = serializers.CharField(max_length=64, required=False, allow_blank=False)


class PaymentIntentRequestSerializer(serializers.Serializer):
    order_no = serializers.CharField(max_length=32)
    provider = serializers.CharField(max_length=32, required=False, allow_blank=False, default="MOCK_PAY")


class PaymentWebhookRequestSerializer(serializers.Serializer):
    payment_reference = serializers.CharField(max_length=64)
    provider = serializers.CharField(max_length=32, required=False, allow_blank=False, default="MOCK_PAY")
    provider_transaction_id = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")
    provider_event_id = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")
    status = serializers.ChoiceField(choices=["SUCCEEDED", "FAILED"])
    paid_amount = serializers.DecimalField(max_digits=12, decimal_places=2)
    currency = serializers.CharField(max_length=8, required=False, default="CNY")
    raw_payload = serializers.JSONField(required=False)


class OrderPassengerSerializer(serializers.ModelSerializer):
    passenger_type_display = serializers.CharField(source="get_passenger_type_display", read_only=True)

    class Meta:
        model = OrderPassenger
        fields = [
            "id",
            "sequence_no",
            "name",
            "id_card",
            "passenger_type",
            "passenger_type_display",
        ]


class OrderTicketSerializer(serializers.ModelSerializer):
    passenger_name = serializers.CharField(source="order_passenger.name", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = OrderTicket
        fields = [
            "id",
            "order_passenger",
            "ticket_number",
            "status",
            "status_display",
            "issued_at",
            "passenger_name",
            "ticket_payload",
        ]


class PaymentRecordSerializer(serializers.ModelSerializer):
    order_no = serializers.CharField(source="order.order_no", read_only=True)

    class Meta:
        model = PaymentRecord
        fields = [
            "payment_reference",
            "order_no",
            "provider",
            "status",
            "expected_amount",
            "paid_amount",
            "currency",
            "provider_transaction_id",
            "provider_event_id",
            "failure_reason",
            "initiated_at",
            "succeeded_at",
            "updated_at",
        ]


class OrderDetailSerializer(serializers.ModelSerializer):
    passengers = OrderPassengerSerializer(many=True, read_only=True)
    tickets = OrderTicketSerializer(many=True, read_only=True)
    payment = PaymentRecordSerializer(read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    flight = serializers.SerializerMethodField()
    counts = serializers.SerializerMethodField()
    source_order_no = serializers.CharField(source="source_order.order_no", read_only=True)

    class Meta:
        model = Order
        fields = [
            "id",
            "order_no",
            "booking_reference",
            "status",
            "status_display",
            "currency",
            "total_amount",
            "contact_name",
            "contact_mobile",
            "hold_id",
            "offer_id",
            "cabin_class",
            "source_order_no",
            "hold_expires_at",
            "payment_succeeded_at",
            "inventory_confirmed_at",
            "ticketing_started_at",
            "ticketed_at",
            "ticketing_task_id",
            "last_error",
            "created_at",
            "updated_at",
            "flight",
            "counts",
            "pricing_snapshot",
            "fare_rules_snapshot",
            "request_snapshot",
            "flight_snapshot",
            "passengers",
            "payment",
            "tickets",
        ]

    def get_flight(self, obj: Order):
        if obj.flight_snapshot:
            return obj.flight_snapshot
        instance = obj.flight_instance
        return {
            "flight_instance_id": instance.id,
            "departure_date": str(instance.departure_date),
        }

    def get_counts(self, obj: Order):
        request_snapshot = obj.request_snapshot or {}
        active_ticket_count = obj.tickets.exclude(status="REFUNDED").count()
        refunded_ticket_count = obj.tickets.filter(status="REFUNDED").count()
        exchanged_ticket_count = obj.tickets.filter(status="EXCHANGED").count()
        return {
            "seated_travelers": int(request_snapshot.get("seated_travelers") or obj.passengers.count()),
            "adult_count": int(request_snapshot.get("adult_count") or 0),
            "child_count": int(request_snapshot.get("child_count") or 0),
            "infant_count": int(request_snapshot.get("infant_count") or 0),
            "ticket_count": obj.tickets.count(),
            "active_ticket_count": active_ticket_count,
            "refunded_ticket_count": refunded_ticket_count,
            "exchanged_ticket_count": exchanged_ticket_count,
        }
