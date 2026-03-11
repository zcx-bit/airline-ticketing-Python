from __future__ import annotations

from django.core.serializers.json import DjangoJSONEncoder
from django.db import models

from apps.supply.models import CabinClass


class FeeMode(models.TextChoices):
    FLAT = "FLAT", "Flat"
    PERCENTAGE = "PERCENTAGE", "Percentage"


class ServiceType(models.TextChoices):
    REFUND = "REFUND", "Refund"
    CHANGE = "CHANGE", "Change"


class ServiceStatus(models.TextChoices):
    COMPLETED = "COMPLETED", "Completed"
    REJECTED = "REJECTED", "Rejected"


class FareRuleProfile(models.Model):
    code = models.CharField(max_length=32, unique=True)
    name = models.CharField(max_length=64)
    route = models.ForeignKey(
        "supply.Route",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="fare_rule_profiles",
        help_text="Optional directional override. Null means global default for the cabin class.",
    )
    cabin_class = models.CharField(max_length=32, choices=CabinClass.choices)
    active = models.BooleanField(default=True)
    priority = models.PositiveSmallIntegerField(default=100)
    currency = models.CharField(max_length=8, default="CNY")

    refund_allowed = models.BooleanField(default=True)
    ancillary_refundable = models.BooleanField(default=False)
    refund_fee_mode = models.CharField(max_length=16, choices=FeeMode.choices, default=FeeMode.PERCENTAGE)
    refund_fee_rate_before_48h = models.DecimalField(max_digits=6, decimal_places=4, default="0.1500")
    refund_fee_rate_within_48h = models.DecimalField(max_digits=6, decimal_places=4, default="0.3000")
    refund_flat_fee_before_48h = models.DecimalField(max_digits=8, decimal_places=2, default="0.00")
    refund_flat_fee_within_48h = models.DecimalField(max_digits=8, decimal_places=2, default="0.00")

    change_allowed = models.BooleanField(default=True)
    allow_same_cabin_only = models.BooleanField(default=False)
    change_fee_mode = models.CharField(max_length=16, choices=FeeMode.choices, default=FeeMode.FLAT)
    change_fee_before_24h = models.DecimalField(max_digits=8, decimal_places=2, default="120.00")
    change_fee_within_24h = models.DecimalField(max_digits=8, decimal_places=2, default="220.00")
    change_fee_rate_before_24h = models.DecimalField(max_digits=6, decimal_places=4, default="0.0000")
    change_fee_rate_within_24h = models.DecimalField(max_digits=6, decimal_places=4, default="0.0000")

    no_show_refund_allowed = models.BooleanField(default=False)
    no_show_change_allowed = models.BooleanField(default=False)
    no_show_refund_fee_rate = models.DecimalField(max_digits=6, decimal_places=4, default="1.0000")
    no_show_change_fee = models.DecimalField(max_digits=8, decimal_places=2, default="500.00")

    notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "fare_rule_profile"
        indexes = [
            models.Index(fields=["active", "cabin_class", "priority"]),
            models.Index(fields=["route", "cabin_class", "active"]),
        ]

    def __str__(self) -> str:
        route_display = self.route_id and str(self.route) or "GLOBAL"
        return f"{self.code} {route_display} {self.cabin_class}"


class ServiceRecord(models.Model):
    member = models.ForeignKey("member.Member", on_delete=models.PROTECT, related_name="service_records")
    order = models.ForeignKey("orders.Order", on_delete=models.PROTECT, related_name="service_records")
    target_order = models.ForeignKey(
        "orders.Order",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="targeted_by_service_records",
    )
    service_no = models.CharField(max_length=32, unique=True, db_index=True)
    service_type = models.CharField(max_length=16, choices=ServiceType.choices)
    status = models.CharField(max_length=16, choices=ServiceStatus.choices, default=ServiceStatus.COMPLETED)
    currency = models.CharField(max_length=8, default="CNY")
    idempotency_key = models.CharField(max_length=64, null=True, blank=True, unique=True)

    passenger_count = models.PositiveSmallIntegerField(default=0)
    fee_amount = models.DecimalField(max_digits=12, decimal_places=2, default="0.00")
    fare_difference_amount = models.DecimalField(max_digits=12, decimal_places=2, default="0.00")
    additional_collection_amount = models.DecimalField(max_digits=12, decimal_places=2, default="0.00")
    refund_amount = models.DecimalField(max_digits=12, decimal_places=2, default="0.00")

    quote_payload = models.JSONField(default=dict, encoder=DjangoJSONEncoder)
    request_payload = models.JSONField(default=dict, encoder=DjangoJSONEncoder)
    result_payload = models.JSONField(default=dict, encoder=DjangoJSONEncoder)

    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "service_record"
        indexes = [
            models.Index(fields=["order", "service_type", "-created_at"]),
            models.Index(fields=["member", "service_type", "-created_at"]),
        ]

    def __str__(self) -> str:
        return self.service_no
