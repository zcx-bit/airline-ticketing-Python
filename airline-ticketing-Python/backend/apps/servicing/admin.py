from django.contrib import admin

from apps.servicing.models import FareRuleProfile, ServiceRecord


@admin.register(FareRuleProfile)
class FareRuleProfileAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "name",
        "route",
        "cabin_class",
        "active",
        "priority",
        "refund_allowed",
        "change_allowed",
    )
    list_filter = ("active", "cabin_class", "refund_allowed", "change_allowed")
    search_fields = ("code", "name", "route__origin__iata_code", "route__destination__iata_code")


@admin.register(ServiceRecord)
class ServiceRecordAdmin(admin.ModelAdmin):
    list_display = (
        "service_no",
        "service_type",
        "status",
        "order",
        "target_order",
        "passenger_count",
        "additional_collection_amount",
        "refund_amount",
        "completed_at",
    )
    list_filter = ("service_type", "status")
    search_fields = ("service_no", "order__order_no", "target_order__order_no", "idempotency_key")
    readonly_fields = ("quote_payload", "request_payload", "result_payload")
