from __future__ import annotations

from datetime import date, time, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from apps.shopping.demand_signals import SearchDemandSignalService
from apps.supply.models import Aircraft, Airport, CabinClass, Flight, FlightInstance, Route, SeatLayout


class OfferQuoteApiTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()

        self.origin = Airport.objects.create(
            iata_code="PVG",
            name="Shanghai Pudong International Airport",
            city="Shanghai",
            country="CN",
            timezone="Asia/Shanghai",
        )
        self.destination = Airport.objects.create(
            iata_code="HND",
            name="Tokyo Haneda Airport",
            city="Tokyo",
            country="JP",
            timezone="Asia/Tokyo",
        )
        self.route = Route.objects.create(
            origin=self.origin,
            destination=self.destination,
            distance_km=1760,
            base_fare_per_km=Decimal("0.820"),
            market_multiplier=Decimal("1.080"),
            weekend_multiplier=Decimal("1.120"),
            directional_bias_multiplier=Decimal("0.980"),
            base_airport_fee=Decimal("110.00"),
            fuel_surcharge=Decimal("128.00"),
        )
        self.aircraft = Aircraft.objects.create(
            code="A321MIX",
            manufacturer="Airbus",
            model="A321 Neo Mixed Cabin",
            seat_capacity=148,
        )
        business_rows = [1, 2, 3, 4]
        economy_rows = list(range(10, 20))
        SeatLayout.objects.bulk_create(
            [
                SeatLayout(
                    aircraft=self.aircraft,
                    cabin_class=CabinClass.BUSINESS,
                    row_number=row,
                    seat_letter=seat,
                )
                for row in business_rows
                for seat in "ACDF"
            ]
            + [
                SeatLayout(
                    aircraft=self.aircraft,
                    cabin_class=CabinClass.ECONOMY,
                    row_number=row,
                    seat_letter=seat,
                )
                for row in economy_rows
                for seat in "ABCDEF"
            ]
        )
        self.flight = Flight.objects.create(
            airline_code="OA",
            flight_no="8001",
            route=self.route,
            aircraft=self.aircraft,
            scheduled_departure_time=time(9, 0),
            scheduled_arrival_time=time(12, 20),
            days_of_week="1111111",
            active=True,
        )
        self.departure_date = date.today() + timedelta(days=5)
        self.instance = FlightInstance.objects.create(flight=self.flight, departure_date=self.departure_date)

    def test_quote_offer_and_fetch_it(self):
        response = self.client.post(
            "/business/api/v1/offers/quote/",
            {
                "flight_instance_id": self.instance.id,
                "cabin_class": CabinClass.ECONOMY,
                "adult_count": 1,
                "child_count": 1,
                "infant_count": 0,
                "checked_baggage_pieces": 1,
                "include_seat_selection": True,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["success"])
        content = response.data["content"]
        self.assertTrue(content["offer_id"].startswith("ofr_"))
        self.assertEqual(content["offer_version"], "RULE_V1")
        self.assertEqual(content["currency"], settings.OFFER_DEFAULT_CURRENCY)
        self.assertLessEqual(content["remaining_seconds"], settings.OFFER_QUOTE_TTL_SECONDS)
        self.assertEqual(content["inventory"]["cabin_class"], CabinClass.ECONOMY)
        self.assertGreater(Decimal(content["pricing"]["grand_total"]), Decimal("0"))
        self.assertEqual(len(content["pricing"]["factors"]), 8)

        fetch = self.client.get(f"/business/api/v1/offers/{content['offer_id']}/")
        self.assertEqual(fetch.status_code, 200)
        self.assertEqual(fetch.data["content"]["offer_id"], content["offer_id"])
        self.assertLessEqual(fetch.data["content"]["remaining_seconds"], settings.OFFER_QUOTE_TTL_SECONDS)

    def test_search_heat_increases_quote_total(self):
        cold = self.client.post(
            "/business/api/v1/offers/quote/",
            {
                "flight_instance_id": self.instance.id,
                "cabin_class": CabinClass.ECONOMY,
                "adult_count": 1,
                "child_count": 0,
                "infant_count": 0,
                "checked_baggage_pieces": 0,
                "include_seat_selection": False,
            },
            format="json",
        )
        cold_total = Decimal(cold.data["content"]["pricing"]["grand_total"])

        for _ in range(40):
            SearchDemandSignalService.record_search(
                origin=self.route.origin.iata_code,
                destination=self.route.destination.iata_code,
                departure_date=self.departure_date,
            )

        hot = self.client.post(
            "/business/api/v1/offers/quote/",
            {
                "flight_instance_id": self.instance.id,
                "cabin_class": CabinClass.ECONOMY,
                "adult_count": 1,
                "child_count": 0,
                "infant_count": 0,
                "checked_baggage_pieces": 0,
                "include_seat_selection": False,
            },
            format="json",
        )
        hot_total = Decimal(hot.data["content"]["pricing"]["grand_total"])
        self.assertGreater(hot_total, cold_total)
        self.assertEqual(hot.data["content"]["demand_signals"]["route_day_searches"], 40)

    def test_unconfigured_cabin_returns_validation_error(self):
        response = self.client.post(
            "/business/api/v1/offers/quote/",
            {
                "flight_instance_id": self.instance.id,
                "cabin_class": CabinClass.FIRST,
                "adult_count": 1,
                "child_count": 0,
                "infant_count": 0,
                "checked_baggage_pieces": 0,
                "include_seat_selection": False,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.data["success"])
        self.assertIn("requested cabin", response.data["message"])
