from __future__ import annotations

from decimal import Decimal

from django.db import models


class CabinClass(models.TextChoices):
    ECONOMY = "ECONOMY", "Economy"
    PREMIUM_ECONOMY = "PREMIUM_ECONOMY", "Premium Economy"
    BUSINESS = "BUSINESS", "Business"
    FIRST = "FIRST", "First"


class Airport(models.Model):
    """Airport master data."""

    iata_code = models.CharField(max_length=3, unique=True, db_index=True)
    name = models.CharField(max_length=128)
    city = models.CharField(max_length=64, blank=True, default="")
    country = models.CharField(max_length=64, blank=True, default="")
    timezone = models.CharField(
        max_length=64,
        blank=True,
        default="",
        help_text="IANA timezone, e.g. Asia/Shanghai",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "airport"

    def __str__(self) -> str:
        return f"{self.iata_code} - {self.name}"


class Route(models.Model):
    """A directional route: origin -> destination.

    Pricing profile fields are intentionally lightweight in Milestone 2. They give us
    a CRUD-friendly place to store manual pricing knobs before a later ML model takes over.
    """

    origin = models.ForeignKey(Airport, on_delete=models.PROTECT, related_name="routes_from")
    destination = models.ForeignKey(Airport, on_delete=models.PROTECT, related_name="routes_to")
    distance_km = models.PositiveIntegerField(null=True, blank=True)
    active = models.BooleanField(default=True)

    base_fare_per_km = models.DecimalField(
        max_digits=8,
        decimal_places=3,
        default=Decimal("0.480"),
        help_text="Base fare per kilometer before demand multipliers are applied.",
    )
    market_multiplier = models.DecimalField(
        max_digits=6,
        decimal_places=3,
        default=Decimal("1.000"),
        help_text="Long-term market demand level for this directional route.",
    )
    weekend_multiplier = models.DecimalField(
        max_digits=6,
        decimal_places=3,
        default=Decimal("1.060"),
        help_text="Applied on weekend departures.",
    )
    directional_bias_multiplier = models.DecimalField(
        max_digits=6,
        decimal_places=3,
        default=Decimal("1.000"),
        help_text="Manual directional premium/discount used to model outbound-return asymmetry.",
    )
    base_airport_fee = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=Decimal("50.00"),
        help_text="Flat airport/aviation tax proxy per adult passenger.",
    )
    fuel_surcharge = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=Decimal("40.00"),
        help_text="Flat carrier-imposed surcharge proxy per adult passenger.",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "route"
        constraints = [
            models.UniqueConstraint(
                fields=["origin", "destination"], name="uniq_route_origin_destination"
            )
        ]
        indexes = [
            models.Index(fields=["origin", "destination"]),
        ]

    def __str__(self) -> str:
        return f"{self.origin.iata_code}->{self.destination.iata_code}"


class Aircraft(models.Model):
    """Aircraft type (not a specific tail number)."""

    code = models.CharField(max_length=16, unique=True)
    manufacturer = models.CharField(max_length=64, blank=True, default="")
    model = models.CharField(max_length=64, blank=True, default="")
    seat_capacity = models.PositiveSmallIntegerField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "aircraft"

    def __str__(self) -> str:
        return self.code


class SeatType(models.TextChoices):
    STANDARD = "STANDARD", "Standard"
    EXTRA_LEGROOM = "EXTRA_LEGROOM", "Extra Legroom"
    EXIT_ROW = "EXIT_ROW", "Exit Row"
    BULKHEAD = "BULKHEAD", "Bulkhead"


class SeatLayout(models.Model):
    """Seat map template attached to an aircraft type."""

    aircraft = models.ForeignKey(Aircraft, on_delete=models.CASCADE, related_name="seat_layout")

    cabin_class = models.CharField(max_length=32, choices=CabinClass.choices)
    row_number = models.PositiveSmallIntegerField()
    seat_letter = models.CharField(max_length=2)

    seat_type = models.CharField(max_length=32, choices=SeatType.choices, default=SeatType.STANDARD)
    is_selectable = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "seat_layout"
        constraints = [
            models.UniqueConstraint(
                fields=["aircraft", "row_number", "seat_letter"],
                name="uniq_aircraft_row_seat",
            )
        ]
        indexes = [
            models.Index(fields=["aircraft", "cabin_class"]),
        ]

    def __str__(self) -> str:
        return f"{self.aircraft.code} {self.row_number}{self.seat_letter} ({self.cabin_class})"


class Flight(models.Model):
    """Scheduled flight definition (template)."""

    airline_code = models.CharField(max_length=8, default="OA", help_text="Operating airline")
    flight_no = models.CharField(max_length=8, db_index=True)

    route = models.ForeignKey(Route, on_delete=models.PROTECT, related_name="flights")
    aircraft = models.ForeignKey(Aircraft, on_delete=models.PROTECT, related_name="flights")

    scheduled_departure_time = models.TimeField()
    scheduled_arrival_time = models.TimeField()

    # A simple 7-char bitmask, Monday=1 ... Sunday=7, e.g. "1111100".
    days_of_week = models.CharField(max_length=7, default="1111111")

    active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "flight"
        constraints = [
            models.UniqueConstraint(
                fields=["airline_code", "flight_no"],
                name="uniq_airline_flightno",
            )
        ]

    def __str__(self) -> str:
        return f"{self.airline_code}{self.flight_no} {self.route}"


class FlightInstanceStatus(models.TextChoices):
    SCHEDULED = "SCHEDULED", "Scheduled"
    CANCELLED = "CANCELLED", "Cancelled"


class FlightInstance(models.Model):
    """A concrete flight occurrence on a specific departure date."""

    flight = models.ForeignKey(Flight, on_delete=models.CASCADE, related_name="instances")
    departure_date = models.DateField(db_index=True)

    status = models.CharField(
        max_length=32, choices=FlightInstanceStatus.choices, default=FlightInstanceStatus.SCHEDULED
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "flight_instance"
        constraints = [
            models.UniqueConstraint(
                fields=["flight", "departure_date"], name="uniq_flight_departure_date"
            )
        ]
        indexes = [
            models.Index(fields=["departure_date", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.flight} @ {self.departure_date}"
