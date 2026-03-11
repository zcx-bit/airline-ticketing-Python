from __future__ import annotations

import tempfile
from datetime import date, time, timedelta
from decimal import Decimal
from pathlib import Path

from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.supply.models import Aircraft, Airport, CabinClass, Flight, FlightInstance, Route, SeatLayout
from apps.supply.services.instance_generation import generate_flight_instances


@override_settings(PRICING_MIN_TRAIN_ROWS=40)
class PricingModelApiTests(TestCase):
    def setUp(self):
        cache.clear()
        self.tempdir = tempfile.TemporaryDirectory()
        self.override = override_settings(PRICING_MODEL_DIR=self.tempdir.name)
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.addCleanup(self.tempdir.cleanup)

        self.client = APIClient()
        self.origin = Airport.objects.create(
            iata_code="SFO",
            name="San Francisco International Airport",
            city="San Francisco",
            country="US",
            timezone="America/Los_Angeles",
        )
        self.destination = Airport.objects.create(
            iata_code="LAX",
            name="Los Angeles International Airport",
            city="Los Angeles",
            country="US",
            timezone="America/Los_Angeles",
        )
        self.route = Route.objects.create(
            origin=self.origin,
            destination=self.destination,
            distance_km=543,
            base_fare_per_km=Decimal("0.760"),
            market_multiplier=Decimal("1.050"),
            weekend_multiplier=Decimal("1.080"),
            directional_bias_multiplier=Decimal("1.020"),
            base_airport_fee=Decimal("48.00"),
            fuel_surcharge=Decimal("30.00"),
        )
        self.aircraft = Aircraft.objects.create(
            code="A321MIX",
            manufacturer="Airbus",
            model="A321 Neo Mixed Cabin",
            seat_capacity=148,
        )
        SeatLayout.objects.bulk_create(
            [
                SeatLayout(
                    aircraft=self.aircraft,
                    cabin_class=CabinClass.BUSINESS,
                    row_number=row,
                    seat_letter=seat,
                )
                for row in range(1, 5)
                for seat in "ACDF"
            ]
            + [
                SeatLayout(
                    aircraft=self.aircraft,
                    cabin_class=CabinClass.ECONOMY,
                    row_number=row,
                    seat_letter=seat,
                )
                for row in range(10, 21)
                for seat in "ABCDEF"
            ]
        )
        self.flight = Flight.objects.create(
            airline_code="OA",
            flight_no="1001",
            route=self.route,
            aircraft=self.aircraft,
            scheduled_departure_time=time(8, 30),
            scheduled_arrival_time=time(10, 0),
            days_of_week="1111111",
            active=True,
        )
        FlightInstance.objects.create(
            flight=self.flight,
            departure_date=date.today() + timedelta(days=3),
        )
        generate_flight_instances(start_date=date.today(), days=35)
        self.instance = FlightInstance.objects.order_by("departure_date").first()

    def test_train_pricing_model_endpoint_and_activate_offer_inference(self):
        train_response = self.client.post(
            "/business/api/v1/pricing/models/train/",
            {
                "days_ahead": 30,
                "samples_per_instance": 10,
                "activate": True,
                "include_order_history": False,
                "ensure_future_instances": True,
                "random_seed": 7,
            },
            format="json",
        )
        self.assertEqual(train_response.status_code, 201)
        payload = train_response.data["content"]
        self.assertTrue(payload["artifact"]["is_active"])
        self.assertTrue(Path(payload["artifact_path"]).exists())
        self.assertTrue(Path(payload["dataset_path"]).exists())
        self.assertGreater(payload["training_summary"]["rows"], 40)

        active = self.client.get("/business/api/v1/pricing/models/active/")
        self.assertEqual(active.status_code, 200)
        self.assertEqual(active.data["content"]["version"], payload["artifact"]["version"])

        quote = self.client.post(
            "/business/api/v1/offers/quote/",
            {
                "flight_instance_id": self.instance.id,
                "cabin_class": CabinClass.ECONOMY,
                "adult_count": 1,
                "child_count": 0,
                "infant_count": 0,
                "checked_baggage_pieces": 1,
                "include_seat_selection": True,
            },
            format="json",
        )
        self.assertEqual(quote.status_code, 200)
        content = quote.data["content"]
        self.assertEqual(content["offer_version"], "ML_V2")
        self.assertEqual(content["pricing"]["pricing_model"], "ML_V2")
        self.assertTrue(content["pricing"]["inference"]["used_model"])
        self.assertTrue(content["pricing"]["inference"]["model_version"])
        factor_codes = [factor["code"] for factor in content["pricing"]["factors"]]
        self.assertIn("ml_v2", factor_codes)

    def test_preview_endpoint_works_with_active_model(self):
        self.client.post(
            "/business/api/v1/pricing/models/train/",
            {
                "days_ahead": 25,
                "samples_per_instance": 8,
                "activate": True,
                "include_order_history": False,
                "ensure_future_instances": True,
                "random_seed": 11,
            },
            format="json",
        )
        response = self.client.post(
            "/business/api/v1/pricing/preview/",
            {
                "flight_instance_id": self.instance.id,
                "cabin_class": CabinClass.BUSINESS,
                "adult_count": 1,
                "child_count": 0,
                "infant_count": 0,
                "checked_baggage_pieces": 0,
                "include_seat_selection": False,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["content"]["inference"]["used_model"])
        self.assertTrue(response.data["content"]["inference"]["model_version"])
