from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, time, timedelta
from decimal import Decimal

from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient

from apps.inventory.services import InventoryHoldService
from apps.member.models import Member
from apps.offers.services import OfferQuoteService
from apps.supply.models import Aircraft, Airport, CabinClass, Flight, FlightInstance, Route, SeatLayout
from core.jwt_utils import create_token


@override_settings(HOLD_BACKEND="local", HOLD_TTL_SECONDS=120)
class InventoryHoldApiTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.member = Member.objects.create(mobile="13800000000")
        self.client.credentials(HTTP_TOKEN=create_token(member_id=self.member.id, mobile=self.member.mobile))

        self.origin = Airport.objects.create(
            iata_code="SHA",
            name="Shanghai Hongqiao International Airport",
            city="Shanghai",
            country="CN",
            timezone="Asia/Shanghai",
        )
        self.destination = Airport.objects.create(
            iata_code="PEK",
            name="Beijing Capital International Airport",
            city="Beijing",
            country="CN",
            timezone="Asia/Shanghai",
        )
        self.route = Route.objects.create(
            origin=self.origin,
            destination=self.destination,
            distance_km=1088,
            base_fare_per_km=Decimal("0.700"),
            market_multiplier=Decimal("1.050"),
            directional_bias_multiplier=Decimal("1.000"),
            base_airport_fee=Decimal("60.00"),
            fuel_surcharge=Decimal("50.00"),
        )
        self.aircraft = Aircraft.objects.create(code="TEST320", manufacturer="Airbus", model="A320", seat_capacity=4)
        SeatLayout.objects.bulk_create(
            [
                SeatLayout(
                    aircraft=self.aircraft,
                    cabin_class=CabinClass.ECONOMY,
                    row_number=1,
                    seat_letter=seat,
                )
                for seat in ["A", "B", "C", "D"]
            ]
        )
        self.flight = Flight.objects.create(
            airline_code="OA",
            flight_no="3001",
            route=self.route,
            aircraft=self.aircraft,
            scheduled_departure_time=time(9, 10),
            scheduled_arrival_time=time(11, 15),
            days_of_week="1111111",
            active=True,
        )
        self.instance = FlightInstance.objects.create(
            flight=self.flight,
            departure_date=date.today() + timedelta(days=5),
        )

    def _quote_offer(self, *, adult_count: int = 1) -> dict:
        response = self.client.post(
            "/business/api/v1/offers/quote/",
            {
                "flight_instance_id": self.instance.id,
                "cabin_class": CabinClass.ECONOMY,
                "adult_count": adult_count,
                "child_count": 0,
                "infant_count": 0,
                "checked_baggage_pieces": 0,
                "include_seat_selection": False,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        return response.data["content"]

    def test_create_get_and_release_hold(self):
        offer = self._quote_offer(adult_count=2)

        response = self.client.post(
            "/business/api/v1/holds/",
            {"offer_id": offer["offer_id"]},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data["success"])
        hold = response.data["content"]
        self.assertTrue(hold["hold_id"].startswith("hld_"))
        self.assertEqual(hold["inventory_after_hold"]["requested_quantity"], 2)
        self.assertEqual(hold["inventory_after_hold"]["available"], 2)

        fetched = self.client.get(f"/business/api/v1/holds/{hold['hold_id']}/")
        self.assertEqual(fetched.status_code, 200)
        self.assertEqual(fetched.data["content"]["hold_id"], hold["hold_id"])
        self.assertLessEqual(fetched.data["content"]["remaining_seconds"], 120)

        released = self.client.post(f"/business/api/v1/holds/{hold['hold_id']}/release/", {}, format="json")
        self.assertEqual(released.status_code, 200)
        self.assertEqual(released.data["content"]["status"], "RELEASED")

        missing = self.client.get(f"/business/api/v1/holds/{hold['hold_id']}/")
        self.assertEqual(missing.status_code, 404)

    def test_hold_reduces_real_time_offer_availability(self):
        first_offer = self._quote_offer(adult_count=1)
        create = self.client.post("/business/api/v1/holds/", {"offer_id": first_offer["offer_id"]}, format="json")
        self.assertEqual(create.status_code, 201)

        refreshed_offer = self.client.get(f"/business/api/v1/offers/{first_offer['offer_id']}/")
        self.assertEqual(refreshed_offer.status_code, 200)
        self.assertEqual(refreshed_offer.data["content"]["inventory"]["held_count"], 1)
        self.assertEqual(refreshed_offer.data["content"]["inventory"]["available_estimate"], 3)

        second_offer = self._quote_offer(adult_count=1)
        self.assertEqual(second_offer["inventory"]["held_count"], 1)
        self.assertEqual(second_offer["inventory"]["available_estimate"], 3)
        self.assertTrue(second_offer["inventory"]["is_real_time"])

    def test_concurrent_holds_do_not_oversell_local_capacity(self):
        offer = self._quote_offer(adult_count=1)

        def attempt() -> bool:
            try:
                InventoryHoldService.create_from_offer_payload(offer, member=self.member)
                return True
            except ValidationError:
                return False

        with ThreadPoolExecutor(max_workers=8) as executor:
            results = list(executor.map(lambda _: attempt(), range(8)))

        self.assertEqual(sum(results), 4)
        self.assertGreaterEqual(results.count(False), 4)
