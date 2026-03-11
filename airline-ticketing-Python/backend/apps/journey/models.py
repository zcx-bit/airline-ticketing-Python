from __future__ import annotations

from django.core.serializers.json import DjangoJSONEncoder
from django.db import models
from django.db.models import Q


class SeatAssignmentStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Active"
    RELEASED = "RELEASED", "Released"


class SeatAssignmentSource(models.TextChoices):
    MANUAL = "MANUAL", "Manual"
    AUTO_CHECKIN = "AUTO_CHECKIN", "Auto Check-in"


class BaggagePurchaseStatus(models.TextChoices):
    PURCHASED = "PURCHASED", "Purchased"
    VOIDED = "VOIDED", "Voided"
    REFUNDED = "REFUNDED", "Refunded"


class CheckinStatus(models.TextChoices):
    CHECKED_IN = "CHECKED_IN", "Checked In"
    CANCELLED = "CANCELLED", "Cancelled"


class SeatAssignment(models.Model):
    order = models.ForeignKey("orders.Order", on_delete=models.CASCADE, related_name="seat_assignments")
    order_ticket = models.ForeignKey("orders.OrderTicket", on_delete=models.CASCADE, related_name="seat_assignments")
    order_passenger = models.ForeignKey(
        "orders.OrderPassenger",
        on_delete=models.CASCADE,
        related_name="seat_assignments",
    )
    flight_instance = models.ForeignKey(
        "supply.FlightInstance",
        on_delete=models.CASCADE,
        related_name="seat_assignments",
    )
    seat_layout = models.ForeignKey(
        "supply.SeatLayout",
        on_delete=models.PROTECT,
        related_name="seat_assignments",
    )
    status = models.CharField(max_length=16, choices=SeatAssignmentStatus.choices, default=SeatAssignmentStatus.ACTIVE)
    source = models.CharField(max_length=16, choices=SeatAssignmentSource.choices, default=SeatAssignmentSource.MANUAL)
    fee_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    currency = models.CharField(max_length=8, default="CNY")
    is_auto_assigned = models.BooleanField(default=False)
    note = models.CharField(max_length=255, blank=True, default="")
    assigned_at = models.DateTimeField(auto_now_add=True)
    released_at = models.DateTimeField(null=True, blank=True)
    release_reason = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        db_table = "journey_seat_assignment"
        indexes = [
            models.Index(fields=["order", "status"]),
            models.Index(fields=["flight_instance", "status"]),
            models.Index(fields=["order_ticket", "status"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["order_ticket"],
                condition=Q(status=SeatAssignmentStatus.ACTIVE),
                name="uniq_active_seat_per_ticket",
            ),
            models.UniqueConstraint(
                fields=["flight_instance", "seat_layout"],
                condition=Q(status=SeatAssignmentStatus.ACTIVE),
                name="uniq_active_seat_per_flight",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.order.order_no}:{self.seat_layout.row_number}{self.seat_layout.seat_letter}"


class BaggagePurchase(models.Model):
    order = models.ForeignKey("orders.Order", on_delete=models.CASCADE, related_name="baggage_purchases")
    order_passenger = models.ForeignKey(
        "orders.OrderPassenger",
        on_delete=models.CASCADE,
        related_name="baggage_purchases",
    )
    pieces = models.PositiveSmallIntegerField(default=1)
    total_weight_kg = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    status = models.CharField(max_length=16, choices=BaggagePurchaseStatus.choices, default=BaggagePurchaseStatus.PURCHASED)
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    currency = models.CharField(max_length=8, default="CNY")
    baggage_payload = models.JSONField(default=dict, encoder=DjangoJSONEncoder)
    purchased_at = models.DateTimeField(auto_now_add=True)
    voided_at = models.DateTimeField(null=True, blank=True)
    void_reason = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        db_table = "journey_baggage_purchase"
        indexes = [
            models.Index(fields=["order", "status"]),
            models.Index(fields=["order_passenger", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.order.order_no}:{self.order_passenger.name}:{self.pieces}pc"


class CheckinRecord(models.Model):
    order = models.ForeignKey("orders.Order", on_delete=models.CASCADE, related_name="checkins")
    order_ticket = models.OneToOneField(
        "orders.OrderTicket",
        on_delete=models.CASCADE,
        related_name="checkin",
    )
    order_passenger = models.ForeignKey(
        "orders.OrderPassenger",
        on_delete=models.CASCADE,
        related_name="checkins",
    )
    flight_instance = models.ForeignKey(
        "supply.FlightInstance",
        on_delete=models.CASCADE,
        related_name="checkins",
    )
    seat_assignment = models.ForeignKey(
        SeatAssignment,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="checkins",
    )
    status = models.CharField(max_length=16, choices=CheckinStatus.choices, default=CheckinStatus.CHECKED_IN)
    boarding_pass_no = models.CharField(max_length=32, unique=True, db_index=True)
    boarding_pass_payload = models.JSONField(default=dict, encoder=DjangoJSONEncoder)
    channel = models.CharField(max_length=32, default="ONLINE")
    checked_in_at = models.DateTimeField(auto_now_add=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "journey_checkin_record"
        indexes = [
            models.Index(fields=["order", "status"]),
            models.Index(fields=["flight_instance", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.boarding_pass_no}:{self.order_passenger.name}"
