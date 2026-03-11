from django.contrib import admin

from apps.supply.models import Aircraft, Airport, Flight, FlightInstance, Route, SeatLayout


@admin.register(Airport)
class AirportAdmin(admin.ModelAdmin):
    list_display = ("iata_code", "name", "city", "country", "timezone")
    search_fields = ("iata_code", "name", "city")


@admin.register(Route)
class RouteAdmin(admin.ModelAdmin):
    list_display = (
        "origin",
        "destination",
        "distance_km",
        "base_fare_per_km",
        "market_multiplier",
        "directional_bias_multiplier",
        "active",
    )
    list_filter = ("active",)
    search_fields = ("origin__iata_code", "destination__iata_code")


@admin.register(Aircraft)
class AircraftAdmin(admin.ModelAdmin):
    list_display = ("code", "manufacturer", "model", "seat_capacity")
    search_fields = ("code", "manufacturer", "model")


@admin.register(SeatLayout)
class SeatLayoutAdmin(admin.ModelAdmin):
    list_display = ("aircraft", "cabin_class", "row_number", "seat_letter", "seat_type", "is_selectable")
    list_filter = ("aircraft", "cabin_class", "seat_type", "is_selectable")
    search_fields = ("aircraft__code",)


@admin.register(Flight)
class FlightAdmin(admin.ModelAdmin):
    list_display = ("airline_code", "flight_no", "route", "aircraft", "active")
    list_filter = ("airline_code", "active")
    search_fields = ("flight_no",)


@admin.register(FlightInstance)
class FlightInstanceAdmin(admin.ModelAdmin):
    list_display = ("flight", "departure_date", "status")
    list_filter = ("status",)
    search_fields = ("flight__flight_no",)
