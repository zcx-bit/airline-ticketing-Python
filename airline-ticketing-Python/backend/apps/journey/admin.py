from django.contrib import admin

from apps.journey.models import BaggagePurchase, CheckinRecord, SeatAssignment


@admin.register(SeatAssignment)
class SeatAssignmentAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "order",
        "order_passenger",
        "flight_instance",
        "seat_layout",
        "status",
        "source",
        "fee_amount",
        "assigned_at",
    )
    list_filter = ("status", "source", "flight_instance")
    search_fields = ("order__order_no", "order_passenger__name", "seat_layout__seat_letter")


@admin.register(BaggagePurchase)
class BaggagePurchaseAdmin(admin.ModelAdmin):
    list_display = ("id", "order", "order_passenger", "pieces", "total_weight_kg", "amount", "status", "purchased_at")
    list_filter = ("status",)
    search_fields = ("order__order_no", "order_passenger__name")


@admin.register(CheckinRecord)
class CheckinRecordAdmin(admin.ModelAdmin):
    list_display = ("id", "boarding_pass_no", "order", "order_passenger", "status", "channel", "checked_in_at")
    list_filter = ("status", "channel")
    search_fields = ("boarding_pass_no", "order__order_no", "order_passenger__name")
