from django.contrib import admin

from apps.pricing.models import PricingModelArtifact


@admin.register(PricingModelArtifact)
class PricingModelArtifactAdmin(admin.ModelAdmin):
    list_display = (
        "version",
        "model_key",
        "algorithm",
        "status",
        "is_active",
        "trained_at",
        "activated_at",
    )
    list_filter = ("model_key", "status", "is_active", "algorithm")
    search_fields = ("version", "model_key", "algorithm")
    readonly_fields = ("metrics", "training_summary", "feature_columns", "trained_at", "activated_at", "last_loaded_at")
