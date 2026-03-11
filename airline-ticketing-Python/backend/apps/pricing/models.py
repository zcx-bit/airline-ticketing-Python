from __future__ import annotations

from django.core.serializers.json import DjangoJSONEncoder
from django.db import models


class PricingModelStatus(models.TextChoices):
    READY = "READY", "Ready"
    ACTIVE = "ACTIVE", "Active"
    FAILED = "FAILED", "Failed"
    ARCHIVED = "ARCHIVED", "Archived"


class PricingModelArtifact(models.Model):
    model_key = models.CharField(max_length=64, default="offer_multiplier", db_index=True)
    version = models.CharField(max_length=64, unique=True, db_index=True)
    algorithm = models.CharField(max_length=64, default="GradientBoostingRegressor")
    status = models.CharField(max_length=16, choices=PricingModelStatus.choices, default=PricingModelStatus.READY)
    is_active = models.BooleanField(default=False)

    artifact_path = models.CharField(max_length=512)
    dataset_path = models.CharField(max_length=512, blank=True, default="")

    metrics = models.JSONField(default=dict, encoder=DjangoJSONEncoder)
    training_summary = models.JSONField(default=dict, encoder=DjangoJSONEncoder)
    feature_columns = models.JSONField(default=list, encoder=DjangoJSONEncoder)

    trained_at = models.DateTimeField(null=True, blank=True)
    activated_at = models.DateTimeField(null=True, blank=True)
    last_loaded_at = models.DateTimeField(null=True, blank=True)

    notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "pricing_model_artifact"
        indexes = [
            models.Index(fields=["model_key", "is_active"]),
            models.Index(fields=["status", "-trained_at"]),
        ]

    def __str__(self) -> str:
        suffix = "*" if self.is_active else ""
        return f"{self.version}{suffix}"
