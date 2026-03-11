from __future__ import annotations

from itertools import islice

from rest_framework import serializers

from apps.supply.models import Aircraft, Airport, CabinClass, Flight, FlightInstance, Route, SeatLayout, SeatType


def _clean_upper_code(value: str) -> str:
    return str(value or "").strip().upper()


def _ensure_default_seat_layout(aircraft: Aircraft) -> None:
    seat_capacity = int(aircraft.seat_capacity or 0)
    if seat_capacity <= 0 or aircraft.seat_layout.exists():
        return

    seat_letters = ["A", "B", "C", "D", "E", "F"]
    rows = []
    remaining = seat_capacity
    row_number = 1
    while remaining > 0:
        seats_in_row = min(remaining, len(seat_letters))
        for seat_letter in islice(seat_letters, seats_in_row):
            rows.append(
                SeatLayout(
                    aircraft=aircraft,
                    cabin_class=CabinClass.ECONOMY,
                    row_number=row_number,
                    seat_letter=seat_letter,
                    seat_type=SeatType.STANDARD,
                    is_selectable=True,
                )
            )
        remaining -= seats_in_row
        row_number += 1

    SeatLayout.objects.bulk_create(rows, ignore_conflicts=True)


class AirportSerializer(serializers.ModelSerializer):
    class Meta:
        model = Airport
        fields = [
            "id",
            "iata_code",
            "name",
            "city",
            "country",
            "timezone",
        ]

    def validate_iata_code(self, value: str) -> str:
        cleaned = _clean_upper_code(value)
        if len(cleaned) != 3:
            raise serializers.ValidationError("IATA code must be exactly 3 letters")
        return cleaned

    def validate_name(self, value: str) -> str:
        cleaned = str(value or "").strip()
        if not cleaned:
            raise serializers.ValidationError("airport name is required")
        return cleaned

    def validate_timezone(self, value: str) -> str:
        return str(value or "").strip()

    def validate_city(self, value: str) -> str:
        return str(value or "").strip()

    def validate_country(self, value: str) -> str:
        return str(value or "").strip()


class RouteSerializer(serializers.ModelSerializer):
    origin_iata = serializers.CharField(source="origin.iata_code", read_only=True)
    destination_iata = serializers.CharField(source="destination.iata_code", read_only=True)

    class Meta:
        model = Route
        fields = [
            "id",
            "origin",
            "destination",
            "origin_iata",
            "destination_iata",
            "distance_km",
            "active",
            "base_fare_per_km",
            "market_multiplier",
            "weekend_multiplier",
            "directional_bias_multiplier",
            "base_airport_fee",
            "fuel_surcharge",
        ]

    def validate(self, attrs):
        origin = attrs.get("origin") or getattr(self.instance, "origin", None)
        destination = attrs.get("destination") or getattr(self.instance, "destination", None)
        if origin is not None and destination is not None and origin.pk == destination.pk:
            raise serializers.ValidationError("origin and destination must be different airports")
        return attrs


class AircraftSerializer(serializers.ModelSerializer):
    class Meta:
        model = Aircraft
        fields = ["id", "code", "manufacturer", "model", "seat_capacity"]

    def validate_code(self, value: str) -> str:
        cleaned = _clean_upper_code(value)
        if not cleaned:
            raise serializers.ValidationError("aircraft code is required")
        return cleaned

    def validate_manufacturer(self, value: str) -> str:
        return str(value or "").strip()

    def validate_model(self, value: str) -> str:
        return str(value or "").strip()

    def create(self, validated_data):
        aircraft = super().create(validated_data)
        _ensure_default_seat_layout(aircraft)
        return aircraft

    def update(self, instance, validated_data):
        aircraft = super().update(instance, validated_data)
        _ensure_default_seat_layout(aircraft)
        return aircraft


class SeatLayoutSerializer(serializers.ModelSerializer):
    aircraft_code = serializers.CharField(source="aircraft.code", read_only=True)

    class Meta:
        model = SeatLayout
        fields = [
            "id",
            "aircraft",
            "aircraft_code",
            "cabin_class",
            "row_number",
            "seat_letter",
            "seat_type",
            "is_selectable",
        ]


class FlightSerializer(serializers.ModelSerializer):
    origin = serializers.CharField(source="route.origin.iata_code", read_only=True)
    destination = serializers.CharField(source="route.destination.iata_code", read_only=True)
    aircraft_code = serializers.CharField(source="aircraft.code", read_only=True)

    class Meta:
        model = Flight
        fields = [
            "id",
            "airline_code",
            "flight_no",
            "route",
            "origin",
            "destination",
            "aircraft",
            "aircraft_code",
            "scheduled_departure_time",
            "scheduled_arrival_time",
            "days_of_week",
            "active",
        ]

    def validate_airline_code(self, value: str) -> str:
        cleaned = _clean_upper_code(value)
        if not cleaned:
            raise serializers.ValidationError("airline code is required")
        return cleaned

    def validate_flight_no(self, value: str) -> str:
        cleaned = str(value or "").strip().upper()
        if not cleaned:
            raise serializers.ValidationError("flight number is required")
        return cleaned

    def validate_days_of_week(self, value: str) -> str:
        cleaned = str(value or "").strip()
        if len(cleaned) != 7 or any(char not in {"0", "1"} for char in cleaned):
            raise serializers.ValidationError("days_of_week must be a 7-character 0/1 mask")
        return cleaned


class FlightInstanceSerializer(serializers.ModelSerializer):
    flight_display = serializers.SerializerMethodField()

    class Meta:
        model = FlightInstance
        fields = ["id", "flight", "flight_display", "departure_date", "status"]

    def get_flight_display(self, obj: FlightInstance) -> str:
        return f"{obj.flight.airline_code}{obj.flight.flight_no}"
