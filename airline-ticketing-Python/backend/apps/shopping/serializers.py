from __future__ import annotations

from rest_framework import serializers

from apps.supply.models import FlightInstance


class FlightSearchQuerySerializer(serializers.Serializer):
    """Validated query params for one-way flight shopping.

    Milestone 1 intentionally focuses on the read path only:
    - exact origin / destination / departure_date
    - optional airline filter
    - optional departure-time window
    - deterministic pagination & sorting
    """

    SORT_DEPARTURE_TIME = "departure_time"
    SORT_ARRIVAL_TIME = "arrival_time"
    SORT_FLIGHT_NO = "flight_no"
    SORT_CHOICES = [
        SORT_DEPARTURE_TIME,
        SORT_ARRIVAL_TIME,
        SORT_FLIGHT_NO,
    ]

    origin = serializers.CharField(max_length=3)
    destination = serializers.CharField(max_length=3)
    departure_date = serializers.DateField()

    airline_code = serializers.CharField(max_length=8, required=False, allow_blank=False)
    departure_time_from = serializers.TimeField(required=False)
    departure_time_to = serializers.TimeField(required=False)

    page = serializers.IntegerField(required=False, min_value=1, default=1)
    page_size = serializers.IntegerField(required=False, min_value=1, max_value=100, default=20)
    sort = serializers.ChoiceField(required=False, choices=SORT_CHOICES, default=SORT_DEPARTURE_TIME)

    def validate_origin(self, value: str) -> str:
        return value.upper()

    def validate_destination(self, value: str) -> str:
        return value.upper()

    def validate_airline_code(self, value: str) -> str:
        return value.upper()

    def validate(self, attrs):
        if attrs["origin"] == attrs["destination"]:
            raise serializers.ValidationError("origin and destination cannot be the same")

        time_from = attrs.get("departure_time_from")
        time_to = attrs.get("departure_time_to")
        if time_from and time_to and time_from > time_to:
            raise serializers.ValidationError(
                "departure_time_from cannot be later than departure_time_to"
            )

        return attrs


class FlightSearchResultSerializer(serializers.ModelSerializer):
    flight_instance_id = serializers.IntegerField(source="id", read_only=True)
    flight_id = serializers.IntegerField(source="flight.id", read_only=True)
    flight_display = serializers.SerializerMethodField()

    origin = serializers.SerializerMethodField()
    destination = serializers.SerializerMethodField()
    scheduled_departure_time = serializers.TimeField(source="flight.scheduled_departure_time", read_only=True)
    scheduled_arrival_time = serializers.TimeField(source="flight.scheduled_arrival_time", read_only=True)
    aircraft = serializers.SerializerMethodField()
    inventory_preview = serializers.SerializerMethodField()

    class Meta:
        model = FlightInstance
        fields = [
            "flight_instance_id",
            "flight_id",
            "flight_display",
            "departure_date",
            "status",
            "origin",
            "destination",
            "scheduled_departure_time",
            "scheduled_arrival_time",
            "aircraft",
            "inventory_preview",
        ]

    def get_flight_display(self, obj: FlightInstance) -> str:
        return f"{obj.flight.airline_code}{obj.flight.flight_no}"

    def get_origin(self, obj: FlightInstance) -> dict:
        airport = obj.flight.route.origin
        return {
            "iata_code": airport.iata_code,
            "name": airport.name,
            "city": airport.city,
            "country": airport.country,
            "timezone": airport.timezone,
        }

    def get_destination(self, obj: FlightInstance) -> dict:
        airport = obj.flight.route.destination
        return {
            "iata_code": airport.iata_code,
            "name": airport.name,
            "city": airport.city,
            "country": airport.country,
            "timezone": airport.timezone,
        }

    def get_aircraft(self, obj: FlightInstance) -> dict:
        aircraft = obj.flight.aircraft
        return {
            "code": aircraft.code,
            "manufacturer": aircraft.manufacturer,
            "model": aircraft.model,
        }

    def get_inventory_preview(self, obj: FlightInstance) -> dict:
        seat_count_by_aircraft: dict[int, int] = self.context.get("seat_count_by_aircraft", {})
        estimated_capacity = obj.flight.aircraft.seat_capacity or seat_count_by_aircraft.get(
            obj.flight.aircraft_id, 0
        )
        return {
            "available_estimate": estimated_capacity,
            "source": "aircraft_capacity",
            "is_real_time": False,
        }

    def to_representation(self, instance: FlightInstance) -> dict:
        payload = super().to_representation(instance)
        payload["airline_code"] = instance.flight.airline_code
        payload["flight_no"] = instance.flight.flight_no
        return payload
