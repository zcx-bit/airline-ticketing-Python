from __future__ import annotations

from django.core.serializers.json import DjangoJSONEncoder
from django.db import models

from apps.member.models import PassengerType
from apps.supply.models import CabinClass


class OrderStatus(models.TextChoices):
    PENDING_PAYMENT = "PENDING_PAYMENT", "Pending Payment"
    PAID = "PAID", "Paid"
    TICKETING = "TICKETING", "Ticketing"
    TICKETED = "TICKETED", "Ticketed"
    PAYMENT_FAILED = "PAYMENT_FAILED", "Payment Failed"
    TICKETING_FAILED = "TICKETING_FAILED", "Ticketing Failed"
    CANCELLED = "CANCELLED", "Cancelled"
    PARTIALLY_REFUNDED = "PARTIALLY_REFUNDED", "Partially Refunded"
    REFUNDED = "REFUNDED", "Refunded"
    EXCHANGED = "EXCHANGED", "Exchanged"


class PaymentStatus(models.TextChoices):
    INITIATED = "INITIATED", "Initiated"
    SUCCEEDED = "SUCCEEDED", "Succeeded"
    FAILED = "FAILED", "Failed"


class TicketStatus(models.TextChoices):
    ISSUED = "ISSUED", "Issued"
    REFUNDED = "REFUNDED", "Refunded"
    EXCHANGED = "EXCHANGED", "Exchanged"


class Order(models.Model):
    member = models.ForeignKey("member.Member", on_delete=models.PROTECT, related_name="orders")
    order_no = models.CharField(max_length=32, unique=True, db_index=True)

    hold_id = models.CharField(max_length=64, unique=True)
    offer_id = models.CharField(max_length=64, db_index=True)

    source_order = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="derived_orders",
    )
    flight_instance = models.ForeignKey(
        "supply.FlightInstance", on_delete=models.PROTECT, related_name="orders"
    )
    cabin_class = models.CharField(max_length=32, choices=CabinClass.choices)
    status = models.CharField(
        max_length=32,
        choices=OrderStatus.choices,
        default=OrderStatus.PENDING_PAYMENT,
        db_index=True,
    )

    currency = models.CharField(max_length=8, default="CNY")
    total_amount = models.DecimalField(max_digits=12, decimal_places=2)

    pricing_snapshot = models.JSONField(default=dict, encoder=DjangoJSONEncoder)
    fare_rules_snapshot = models.JSONField(default=dict, encoder=DjangoJSONEncoder)
    request_snapshot = models.JSONField(default=dict, encoder=DjangoJSONEncoder)
    flight_snapshot = models.JSONField(default=dict, encoder=DjangoJSONEncoder)

    contact_name = models.CharField(max_length=64)
    contact_mobile = models.CharField(max_length=32)
    hold_expires_at = models.DateTimeField(null=True, blank=True)

    idempotency_key = models.CharField(max_length=64, null=True, blank=True, unique=True)
    booking_reference = models.CharField(max_length=8, null=True, blank=True, unique=True)

    payment_succeeded_at = models.DateTimeField(null=True, blank=True)
    inventory_confirmed_at = models.DateTimeField(null=True, blank=True)
    ticketing_started_at = models.DateTimeField(null=True, blank=True)
    ticketed_at = models.DateTimeField(null=True, blank=True)

    ticketing_task_id = models.CharField(max_length=128, blank=True, default="")
    last_error = models.TextField(blank=True, default="")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "order_record"
        indexes = [
            models.Index(fields=["member", "status", "-created_at"]),
            models.Index(fields=["flight_instance", "status"]),
            models.Index(fields=["source_order", "status"]),
        ]

    def __str__(self) -> str:
        return self.order_no


class OrderPassenger(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="passengers")
    member_passenger = models.ForeignKey(
        "member.Passenger",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="order_snapshots",
    )
    sequence_no = models.PositiveSmallIntegerField(default=1)
    name = models.CharField(max_length=64)
    id_card = models.CharField(max_length=32)
    passenger_type = models.CharField(
        max_length=16,
        choices=PassengerType.choices,
        default=PassengerType.ADULT,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "order_passenger"
        ordering = ["sequence_no", "id"]
        constraints = [
            models.UniqueConstraint(fields=["order", "sequence_no"], name="uniq_order_passenger_seq"),
        ]

    def __str__(self) -> str:
        return f"{self.order.order_no}:{self.name}"


class PaymentRecord(models.Model):
    order = models.OneToOneField(Order, on_delete=models.CASCADE, related_name="payment")
    payment_reference = models.CharField(max_length=64, unique=True, db_index=True)
    provider = models.CharField(max_length=32, default="MOCK_PAY")
    status = models.CharField(max_length=16, choices=PaymentStatus.choices, default=PaymentStatus.INITIATED)

    expected_amount = models.DecimalField(max_digits=12, decimal_places=2)
    paid_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=8, default="CNY")

    provider_transaction_id = models.CharField(max_length=64, blank=True, default="")
    provider_event_id = models.CharField(max_length=64, blank=True, default="")
    failure_reason = models.CharField(max_length=256, blank=True, default="")
    last_payload = models.JSONField(default=dict, encoder=DjangoJSONEncoder)

    initiated_at = models.DateTimeField(auto_now_add=True)
    succeeded_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "payment_record"
        indexes = [
            models.Index(fields=["status", "provider"]),
            models.Index(fields=["provider_transaction_id"]),
        ]

    def __str__(self) -> str:
        return self.payment_reference


class OrderTicket(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="tickets")
    order_passenger = models.OneToOneField(
        OrderPassenger,
        on_delete=models.CASCADE,
        related_name="ticket",
    )
    ticket_number = models.CharField(max_length=32, unique=True)
    status = models.CharField(max_length=16, choices=TicketStatus.choices, default=TicketStatus.ISSUED)
    issued_at = models.DateTimeField(auto_now_add=True)
    ticket_payload = models.JSONField(default=dict, encoder=DjangoJSONEncoder)

    class Meta:
        db_table = "order_ticket"
        indexes = [models.Index(fields=["order", "status"])]

    def __str__(self) -> str:
        return self.ticket_number
