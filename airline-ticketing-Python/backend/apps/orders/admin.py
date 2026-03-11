from django.contrib import admin

from apps.orders.models import Order, OrderPassenger, OrderTicket, PaymentRecord


class OrderPassengerInline(admin.TabularInline):
    model = OrderPassenger
    extra = 0
    readonly_fields = ("sequence_no", "name", "id_card", "passenger_type", "created_at")
    can_delete = False


class OrderTicketInline(admin.TabularInline):
    model = OrderTicket
    extra = 0
    readonly_fields = ("ticket_number", "status", "issued_at")
    can_delete = False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        "order_no",
        "member",
        "status",
        "total_amount",
        "currency",
        "cabin_class",
        "source_order",
        "booking_reference",
        "created_at",
    )
    list_filter = ("status", "cabin_class", "currency")
    search_fields = ("order_no", "booking_reference", "member__mobile", "hold_id", "offer_id")
    readonly_fields = (
        "order_no",
        "member",
        "hold_id",
        "offer_id",
        "flight_instance",
        "cabin_class",
        "total_amount",
        "currency",
        "source_order",
        "pricing_snapshot",
        "fare_rules_snapshot",
        "request_snapshot",
        "flight_snapshot",
        "payment_succeeded_at",
        "inventory_confirmed_at",
        "ticketing_started_at",
        "ticketed_at",
        "ticketing_task_id",
        "created_at",
        "updated_at",
    )
    inlines = [OrderPassengerInline, OrderTicketInline]


@admin.register(PaymentRecord)
class PaymentRecordAdmin(admin.ModelAdmin):
    list_display = (
        "payment_reference",
        "order",
        "provider",
        "status",
        "expected_amount",
        "paid_amount",
        "currency",
        "updated_at",
    )
    search_fields = ("payment_reference", "order__order_no", "provider_transaction_id", "provider_event_id")
    readonly_fields = ("initiated_at", "updated_at", "succeeded_at")
