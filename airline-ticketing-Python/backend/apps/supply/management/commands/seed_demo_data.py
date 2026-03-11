from __future__ import annotations

from datetime import date, time
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.servicing.models import FareRuleProfile
from apps.supply.models import Aircraft, Airport, CabinClass, Flight, Route, SeatLayout, SeatType
from apps.supply.services.instance_generation import generate_flight_instances


class Command(BaseCommand):
    help = "Seed demo master data for search + offer pricing milestones."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=15, help="How many future days of flight instances to generate.")
        parser.add_argument("--train-pricing-model", action="store_true", help="Also train and activate a demo pricing model after seeding.")

    @transaction.atomic
    def handle(self, *args, **options):
        days = options["days"]
        train_pricing_model = bool(options.get("train_pricing_model"))

        airports = {
            "SFO": {
                "name": "San Francisco International Airport",
                "city": "San Francisco",
                "country": "US",
                "timezone": "America/Los_Angeles",
            },
            "LAX": {
                "name": "Los Angeles International Airport",
                "city": "Los Angeles",
                "country": "US",
                "timezone": "America/Los_Angeles",
            },
            "SEA": {
                "name": "Seattle-Tacoma International Airport",
                "city": "Seattle",
                "country": "US",
                "timezone": "America/Los_Angeles",
            },
            "JFK": {
                "name": "John F. Kennedy International Airport",
                "city": "New York",
                "country": "US",
                "timezone": "America/New_York",
            },
            "PVG": {
                "name": "Shanghai Pudong International Airport",
                "city": "Shanghai",
                "country": "CN",
                "timezone": "Asia/Shanghai",
            },
            "HND": {
                "name": "Tokyo Haneda Airport",
                "city": "Tokyo",
                "country": "JP",
                "timezone": "Asia/Tokyo",
            },
        }

        airport_models: dict[str, Airport] = {}
        for code, payload in airports.items():
            airport_models[code], _ = Airport.objects.update_or_create(
                iata_code=code,
                defaults=payload,
            )

        routes = [
            ("SFO", "LAX", 543, Decimal("0.760"), Decimal("1.020"), Decimal("1.080"), Decimal("1.000"), Decimal("48.00"), Decimal("30.00")),
            ("LAX", "SFO", 543, Decimal("0.760"), Decimal("1.040"), Decimal("1.080"), Decimal("1.040"), Decimal("48.00"), Decimal("30.00")),
            ("SFO", "SEA", 1092, Decimal("0.690"), Decimal("1.000"), Decimal("1.070"), Decimal("1.000"), Decimal("55.00"), Decimal("45.00")),
            ("SEA", "SFO", 1092, Decimal("0.690"), Decimal("1.020"), Decimal("1.070"), Decimal("1.030"), Decimal("55.00"), Decimal("45.00")),
            ("JFK", "LAX", 3983, Decimal("0.540"), Decimal("1.180"), Decimal("1.090"), Decimal("1.040"), Decimal("82.00"), Decimal("95.00")),
            ("LAX", "JFK", 3983, Decimal("0.540"), Decimal("1.220"), Decimal("1.090"), Decimal("1.100"), Decimal("82.00"), Decimal("95.00")),
            ("PVG", "HND", 1760, Decimal("0.820"), Decimal("1.080"), Decimal("1.120"), Decimal("0.980"), Decimal("110.00"), Decimal("128.00")),
            ("HND", "PVG", 1760, Decimal("0.820"), Decimal("1.160"), Decimal("1.120"), Decimal("1.080"), Decimal("110.00"), Decimal("128.00")),
        ]
        route_models: dict[tuple[str, str], Route] = {}
        for origin, destination, distance_km, base_fare_per_km, market_multiplier, weekend_multiplier, directional_bias_multiplier, base_airport_fee, fuel_surcharge in routes:
            route_models[(origin, destination)], _ = Route.objects.update_or_create(
                origin=airport_models[origin],
                destination=airport_models[destination],
                defaults={
                    "distance_km": distance_km,
                    "active": True,
                    "base_fare_per_km": base_fare_per_km,
                    "market_multiplier": market_multiplier,
                    "weekend_multiplier": weekend_multiplier,
                    "directional_bias_multiplier": directional_bias_multiplier,
                    "base_airport_fee": base_airport_fee,
                    "fuel_surcharge": fuel_surcharge,
                },
            )

        aircraft_definitions = [
            {
                "code": "A320",
                "manufacturer": "Airbus",
                "model": "A320-200",
                "seat_capacity": 180,
                "layout": {
                    CabinClass.ECONOMY: {"rows": range(1, 31), "letters": list("ABCDEF")},
                },
            },
            {
                "code": "B738",
                "manufacturer": "Boeing",
                "model": "737-800",
                "seat_capacity": 186,
                "layout": {
                    CabinClass.ECONOMY: {"rows": range(1, 32), "letters": list("ABCDEF")},
                },
            },
            {
                "code": "A321MIX",
                "manufacturer": "Airbus",
                "model": "A321 Neo Mixed Cabin",
                "seat_capacity": 148,
                "layout": {
                    CabinClass.BUSINESS: {"rows": range(1, 5), "letters": list("ACDF")},
                    CabinClass.ECONOMY: {"rows": range(10, 32), "letters": list("ABCDEF")},
                },
            },
        ]

        aircraft_models: dict[str, Aircraft] = {}
        for definition in aircraft_definitions:
            aircraft, _ = Aircraft.objects.update_or_create(
                code=definition["code"],
                defaults={
                    "manufacturer": definition["manufacturer"],
                    "model": definition["model"],
                    "seat_capacity": definition["seat_capacity"],
                },
            )
            aircraft_models[definition["code"]] = aircraft
            self._ensure_seat_layout(aircraft, definition["layout"])

        flights = [
            ("OA", "1001", ("SFO", "LAX"), "A320", "08:30", "10:00", "1111111"),
            ("OA", "1003", ("SFO", "LAX"), "B738", "13:45", "15:15", "1111111"),
            ("OA", "1002", ("LAX", "SFO"), "A320", "11:15", "12:45", "1111111"),
            ("OA", "2001", ("SFO", "SEA"), "A320", "09:10", "11:15", "1111100"),
            ("OA", "2002", ("SEA", "SFO"), "A320", "18:20", "20:25", "1111100"),
            ("OA", "3001", ("JFK", "LAX"), "A321MIX", "07:30", "10:55", "1111111"),
            ("OA", "3002", ("LAX", "JFK"), "A321MIX", "14:00", "22:15", "1111111"),
            ("OA", "8001", ("PVG", "HND"), "A321MIX", "09:00", "12:20", "1111111"),
            ("OA", "8002", ("HND", "PVG"), "A321MIX", "14:10", "16:45", "1111111"),
        ]


        self._ensure_fare_rule_profiles(route_models)

        for airline_code, flight_no, route_key, aircraft_code, dep, arr, days_of_week in flights:
            Flight.objects.update_or_create(
                airline_code=airline_code,
                flight_no=flight_no,
                defaults={
                    "route": route_models[route_key],
                    "aircraft": aircraft_models[aircraft_code],
                    "scheduled_departure_time": time.fromisoformat(dep),
                    "scheduled_arrival_time": time.fromisoformat(arr),
                    "days_of_week": days_of_week,
                    "active": True,
                },
            )

        created_instances = generate_flight_instances(start_date=date.today(), days=days)
        message = f"Seeded demo master data and created {created_instances} flight instances."
        if train_pricing_model:
            from apps.pricing.services import PricingModelTrainingService

            result = PricingModelTrainingService.train(
                days_ahead=max(days, 30),
                samples_per_instance=20,
                activate=True,
                include_order_history=True,
                ensure_future_instances=True,
                random_seed=42,
                notes="auto-trained during seed_demo_data",
            )
            artifact = result["artifact"]
            message += f" Trained pricing model {artifact.version}."
        self.stdout.write(self.style.SUCCESS(message))

    def _ensure_seat_layout(self, aircraft: Aircraft, layout_definition: dict) -> None:
        for cabin_class, definition in layout_definition.items():
            rows = list(definition["rows"])
            for row_number in rows:
                for seat_letter in definition["letters"]:
                    seat_type, is_selectable = self._seat_profile(
                        cabin_class=cabin_class,
                        row_number=row_number,
                        seat_letter=seat_letter,
                        first_row=min(rows),
                    )
                    SeatLayout.objects.update_or_create(
                        aircraft=aircraft,
                        cabin_class=cabin_class,
                        row_number=row_number,
                        seat_letter=seat_letter,
                        defaults={
                            "seat_type": seat_type,
                            "is_selectable": is_selectable,
                        },
                    )

    @staticmethod
    def _seat_profile(*, cabin_class: str, row_number: int, seat_letter: str, first_row: int) -> tuple[str, bool]:
        if row_number == first_row:
            return SeatType.BULKHEAD, True
        if cabin_class == CabinClass.ECONOMY and row_number in {11, 12, 20}:
            return SeatType.EXTRA_LEGROOM, True
        if cabin_class == CabinClass.ECONOMY and row_number in {13, 21}:
            return SeatType.EXIT_ROW, seat_letter not in {"C", "D"}
        return SeatType.STANDARD, True

    def _ensure_fare_rule_profiles(self, route_models: dict[tuple[str, str], Route]) -> None:
        profiles = [
            {
                "code": "ECO_GLOBAL",
                "name": "Global Economy Standard",
                "route": None,
                "cabin_class": CabinClass.ECONOMY,
                "priority": 100,
                "refund_fee_rate_before_48h": Decimal("0.1500"),
                "refund_fee_rate_within_48h": Decimal("0.3000"),
                "change_fee_before_24h": Decimal("120.00"),
                "change_fee_within_24h": Decimal("220.00"),
            },
            {
                "code": "BUS_GLOBAL",
                "name": "Global Business Flex",
                "route": None,
                "cabin_class": CabinClass.BUSINESS,
                "priority": 100,
                "ancillary_refundable": True,
                "refund_fee_rate_before_48h": Decimal("0.0800"),
                "refund_fee_rate_within_48h": Decimal("0.1200"),
                "change_fee_before_24h": Decimal("0.00"),
                "change_fee_within_24h": Decimal("80.00"),
            },
            {
                "code": "PVG_HND_ECO_PEAK",
                "name": "PVG-HND Economy Override",
                "route": route_models[("PVG", "HND")],
                "cabin_class": CabinClass.ECONOMY,
                "priority": 180,
                "refund_fee_rate_before_48h": Decimal("0.1800"),
                "refund_fee_rate_within_48h": Decimal("0.3200"),
                "change_fee_before_24h": Decimal("150.00"),
                "change_fee_within_24h": Decimal("260.00"),
            },
            {
                "code": "HND_PVG_ECO_RETURN",
                "name": "HND-PVG Economy Return Override",
                "route": route_models[("HND", "PVG")],
                "cabin_class": CabinClass.ECONOMY,
                "priority": 180,
                "refund_fee_rate_before_48h": Decimal("0.1200"),
                "refund_fee_rate_within_48h": Decimal("0.2500"),
                "change_fee_before_24h": Decimal("90.00"),
                "change_fee_within_24h": Decimal("170.00"),
            },
        ]

        for definition in profiles:
            route = definition.pop("route")
            FareRuleProfile.objects.update_or_create(
                code=definition["code"],
                defaults={**definition, "route": route, "active": True},
            )

