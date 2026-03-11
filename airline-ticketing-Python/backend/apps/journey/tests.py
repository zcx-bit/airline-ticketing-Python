from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.journey.models import BaggagePurchase, BaggagePurchaseStatus, CheckinRecord, SeatAssignment, SeatAssignmentStatus
from apps.member.models import Member, Passenger, PassengerType
from apps.orders.models import Order, OrderStatus
from apps.supply.models import Aircraft, Airport, CabinClass, Flight, FlightInstance, Route, SeatLayout, SeatType
from core.jwt_utils import create_token


@override_settings(
    HOLD_BACKEND="local",
    HOLD_TTL_SECONDS=180,
    CELERY_TASK_ALWAYS_EAGER=True,
    CELERY_TASK_EAGER_PROPAGATES=True,
    ORDER_TICKETING_INLINE_FALLBACK=True,
    JOURNEY_CHECKIN_OPEN_HOURS=48,
    JOURNEY_CHECKIN_CLOSE_MINUTES=45,
)
class JourneyApiTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.member = Member.objects.create(mobile="13800000000")
        self.client.credentials(HTTP_TOKEN=create_token(member_id=self.member.id, mobile=self.member.mobile))

        self.passenger1 = Passenger.objects.create(
            member=self.member,
            name="Alice Zhang",
            id_card="ID1001",
            passenger_type=PassengerType.ADULT,
        )
        self.passenger2 = Passenger.objects.create(
            member=self.member,
            name="Bob Li",
            id_card="ID1002",
            passenger_type=PassengerType.ADULT,
        )

        self.origin = Airport.objects.create(iata_code="AAA", name="Origin", city="Origin", country="CN", timezone="UTC")
        self.destination = Airport.objects.create(iata_code="BBB", name="Dest", city="Dest", country="CN", timezone="UTC")
        self.alt_destination = Airport.objects.create(iata_code="CCC", name="Alt", city="Alt", country="CN", timezone="UTC")

        self.route = Route.objects.create(
            origin=self.origin,
            destination=self.destination,
            distance_km=880,
            base_fare_per_km=Decimal("0.700"),
            market_multiplier=Decimal("1.000"),
            directional_bias_multiplier=Decimal("1.000"),
            base_airport_fee=Decimal("60.00"),
            fuel_surcharge=Decimal("50.00"),
        )
        self.alt_route = Route.objects.create(
            origin=self.origin,
            destination=self.alt_destination,
            distance_km=1180,
            base_fare_per_km=Decimal("0.820"),
            market_multiplier=Decimal("1.020"),
            directional_bias_multiplier=Decimal("1.000"),
            base_airport_fee=Decimal("62.00"),
            fuel_surcharge=Decimal("55.00"),
        )
        self.aircraft = Aircraft.objects.create(code="JNY320", manufacturer="Airbus", model="A320", seat_capacity=6)
        SeatLayout.objects.bulk_create(
            [
                SeatLayout(aircraft=self.aircraft, cabin_class=CabinClass.ECONOMY, row_number=1, seat_letter="A", seat_type=SeatType.BULKHEAD),
                SeatLayout(aircraft=self.aircraft, cabin_class=CabinClass.ECONOMY, row_number=1, seat_letter="B", seat_type=SeatType.BULKHEAD),
                SeatLayout(aircraft=self.aircraft, cabin_class=CabinClass.ECONOMY, row_number=2, seat_letter="A", seat_type=SeatType.STANDARD),
                SeatLayout(aircraft=self.aircraft, cabin_class=CabinClass.ECONOMY, row_number=2, seat_letter="B", seat_type=SeatType.STANDARD),
                SeatLayout(aircraft=self.aircraft, cabin_class=CabinClass.ECONOMY, row_number=3, seat_letter="A", seat_type=SeatType.EXIT_ROW),
                SeatLayout(aircraft=self.aircraft, cabin_class=CabinClass.ECONOMY, row_number=3, seat_letter="B", seat_type=SeatType.EXTRA_LEGROOM),
            ]
        )
        near_dt = timezone.now() + timedelta(hours=6)
        self.flight = Flight.objects.create(
            airline_code="OA",
            flight_no="6001",
            route=self.route,
            aircraft=self.aircraft,
            scheduled_departure_time=near_dt.time().replace(microsecond=0),
            scheduled_arrival_time=(near_dt + timedelta(hours=2)).time().replace(microsecond=0),
            days_of_week="1111111",
            active=True,
        )
        self.alt_flight = Flight.objects.create(
            airline_code="OA",
            flight_no="6002",
            route=self.alt_route,
            aircraft=self.aircraft,
            scheduled_departure_time=(near_dt + timedelta(hours=3)).time().replace(microsecond=0),
            scheduled_arrival_time=(near_dt + timedelta(hours=5)).time().replace(microsecond=0),
            days_of_week="1111111",
            active=True,
        )
        self.future_instance = FlightInstance.objects.create(flight=self.flight, departure_date=timezone.now().date() + timedelta(days=7))
        self.near_instance = FlightInstance.objects.create(flight=self.flight, departure_date=near_dt.date())
        self.alt_instance = FlightInstance.objects.create(flight=self.alt_flight, departure_date=timezone.now().date() + timedelta(days=9))

    def _quote_offer(self, *, flight_instance_id: int, adult_count: int = 2) -> dict:
        response = self.client.post(
            "/business/api/v1/offers/quote/",
            {
                "flight_instance_id": flight_instance_id,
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

    def _create_hold(self, offer_id: str) -> dict:
        response = self.client.post("/business/api/v1/holds/", {"offer_id": offer_id}, format="json")
        self.assertEqual(response.status_code, 201)
        return response.data["content"]

    def _ticket_order(self, *, flight_instance_id: int, passenger_ids: list[int] | None = None, idem: str = "order-journey-1") -> Order:
        passenger_ids = passenger_ids or [self.passenger1.id, self.passenger2.id]
        offer = self._quote_offer(flight_instance_id=flight_instance_id, adult_count=len(passenger_ids))
        hold = self._create_hold(offer["offer_id"])
        order_resp = self.client.post(
            "/business/api/v1/orders/",
            {
                "hold_id": hold["hold_id"],
                "passenger_ids": passenger_ids,
                "contact_name": "Alice Zhang",
                "contact_mobile": self.member.mobile,
                "idempotency_key": idem,
            },
            format="json",
        )
        self.assertIn(order_resp.status_code, {200, 201})
        order_no = order_resp.data["content"]["order"]["order_no"]
        intent_resp = self.client.post(
            "/business/api/v1/payments/intents/",
            {"order_no": order_no, "provider": "MOCK_PAY"},
            format="json",
        )
        webhook_payload = dict(intent_resp.data["content"]["mock_payment_payload"])
        with self.captureOnCommitCallbacks(execute=True):
            webhook_resp = self.client.post("/business/api/v1/payments/webhook/", webhook_payload, format="json")
        self.assertEqual(webhook_resp.status_code, 200)
        return Order.objects.get(order_no=order_no)

    def test_seat_map_select_conflict_and_release(self):
        order = self._ticket_order(flight_instance_id=self.future_instance.id, idem="journey-seat")
        seat_map_resp = self.client.get(f"/business/api/v1/orders/{order.order_no}/seat-map/")
        self.assertEqual(seat_map_resp.status_code, 200)
        self.assertEqual(seat_map_resp.data["content"]["seat_count"], 6)
        seat_layout_id = SeatLayout.objects.get(aircraft=self.aircraft, row_number=1, seat_letter="A").id

        select_resp = self.client.post(
            f"/business/api/v1/orders/{order.order_no}/seat-select/",
            {"order_passenger_id": order.passengers.first().id, "seat_layout_id": seat_layout_id},
            format="json",
        )
        self.assertEqual(select_resp.status_code, 201)
        self.assertEqual(select_resp.data["content"]["pricing"]["amount"], "60.00")
        self.assertEqual(SeatAssignment.objects.filter(order=order, status=SeatAssignmentStatus.ACTIVE).count(), 1)

        conflict_resp = self.client.post(
            f"/business/api/v1/orders/{order.order_no}/seat-select/",
            {"order_passenger_id": order.passengers.last().id, "seat_layout_id": seat_layout_id},
            format="json",
        )
        self.assertEqual(conflict_resp.status_code, 400)

        release_resp = self.client.post(
            f"/business/api/v1/orders/{order.order_no}/seat-release/",
            {"order_passenger_id": order.passengers.first().id, "reason": "change mind"},
            format="json",
        )
        self.assertEqual(release_resp.status_code, 200)
        self.assertTrue(release_resp.data["content"]["released"])
        self.assertEqual(SeatAssignment.objects.filter(order=order, status=SeatAssignmentStatus.ACTIVE).count(), 0)

    def test_baggage_quote_purchase_and_journey_overview(self):
        order = self._ticket_order(flight_instance_id=self.future_instance.id, idem="journey-bag")
        target_passenger = order.passengers.first()
        quote_resp = self.client.post(
            f"/business/api/v1/orders/{order.order_no}/baggage-quote/",
            {"order_passenger_id": target_passenger.id, "pieces": 2, "total_weight_kg": "50.00"},
            format="json",
        )
        self.assertEqual(quote_resp.status_code, 200)
        self.assertEqual(quote_resp.data["content"]["breakdown"]["total_amount"], "352.00")

        purchase_resp = self.client.post(
            f"/business/api/v1/orders/{order.order_no}/baggage-purchase/",
            {"order_passenger_id": target_passenger.id, "pieces": 2, "total_weight_kg": "50.00"},
            format="json",
        )
        self.assertEqual(purchase_resp.status_code, 201)
        self.assertEqual(BaggagePurchase.objects.filter(order=order, status=BaggagePurchaseStatus.PURCHASED).count(), 1)

        overview_resp = self.client.get(f"/business/api/v1/orders/{order.order_no}/journey/")
        self.assertEqual(overview_resp.status_code, 200)
        self.assertEqual(overview_resp.data["content"]["summary"]["active_baggage_purchase_count"], 1)

    def test_checkin_submit_auto_assigns_seat_and_generates_boarding_pass(self):
        order = self._ticket_order(flight_instance_id=self.near_instance.id, idem="journey-checkin")
        eligibility_resp = self.client.post(
            f"/business/api/v1/orders/{order.order_no}/checkin-eligibility/",
            {},
            format="json",
        )
        self.assertEqual(eligibility_resp.status_code, 200)
        self.assertEqual(eligibility_resp.data["content"]["checkin_window"]["status"], "OPEN")
        self.assertTrue(eligibility_resp.data["content"]["all_eligible"])

        submit_resp = self.client.post(
            f"/business/api/v1/orders/{order.order_no}/checkin-submit/",
            {"channel": "ONLINE"},
            format="json",
        )
        self.assertEqual(submit_resp.status_code, 201)
        self.assertEqual(submit_resp.data["content"]["created_count"], 2)
        self.assertEqual(len(submit_resp.data["content"]["boarding_passes"]), 2)
        self.assertEqual(CheckinRecord.objects.filter(order=order, status="CHECKED_IN").count(), 2)
        self.assertEqual(SeatAssignment.objects.filter(order=order, status=SeatAssignmentStatus.ACTIVE).count(), 2)
        self.assertTrue(all(item["seat_display"] for item in submit_resp.data["content"]["boarding_passes"]))

        seat_layout_id = SeatLayout.objects.get(aircraft=self.aircraft, row_number=2, seat_letter="A").id
        seat_change_resp = self.client.post(
            f"/business/api/v1/orders/{order.order_no}/seat-select/",
            {"order_passenger_id": order.passengers.first().id, "seat_layout_id": seat_layout_id},
            format="json",
        )
        self.assertEqual(seat_change_resp.status_code, 400)

    def test_refund_submit_rejects_checked_in_passenger(self):
        order = self._ticket_order(flight_instance_id=self.near_instance.id, idem="journey-refund-block")
        target_passenger = order.passengers.first()
        submit_checkin_resp = self.client.post(
            f"/business/api/v1/orders/{order.order_no}/checkin-submit/",
            {"order_passenger_ids": [target_passenger.id]},
            format="json",
        )
        self.assertIn(submit_checkin_resp.status_code, {200, 201})

        refund_resp = self.client.post(
            f"/business/api/v1/orders/{order.order_no}/refund-submit/",
            {"passenger_ids": [target_passenger.id], "idempotency_key": "refund-block-1"},
            format="json",
        )
        self.assertEqual(refund_resp.status_code, 400)
        order.refresh_from_db()
        self.assertEqual(order.status, OrderStatus.TICKETED)

    def test_change_submit_releases_source_journey_state(self):
        order = self._ticket_order(flight_instance_id=self.future_instance.id, idem="journey-change")
        passenger = order.passengers.first()
        seat_layout_id = SeatLayout.objects.get(aircraft=self.aircraft, row_number=3, seat_letter="B").id
        select_resp = self.client.post(
            f"/business/api/v1/orders/{order.order_no}/seat-select/",
            {"order_passenger_id": passenger.id, "seat_layout_id": seat_layout_id},
            format="json",
        )
        self.assertEqual(select_resp.status_code, 201)
        bag_resp = self.client.post(
            f"/business/api/v1/orders/{order.order_no}/baggage-purchase/",
            {"order_passenger_id": passenger.id, "pieces": 1, "total_weight_kg": "18.00"},
            format="json",
        )
        self.assertEqual(bag_resp.status_code, 201)

        target_offer = self._quote_offer(flight_instance_id=self.alt_instance.id)
        target_hold = self._create_hold(target_offer["offer_id"])
        with self.captureOnCommitCallbacks(execute=True):
            change_resp = self.client.post(
                f"/business/api/v1/orders/{order.order_no}/change-submit/",
                {"new_hold_id": target_hold["hold_id"], "idempotency_key": "journey-change-submit"},
                format="json",
            )
        self.assertEqual(change_resp.status_code, 201)
        order.refresh_from_db()
        self.assertEqual(order.status, OrderStatus.EXCHANGED)
        self.assertEqual(SeatAssignment.objects.filter(order=order, status=SeatAssignmentStatus.ACTIVE).count(), 0)
        self.assertEqual(BaggagePurchase.objects.filter(order=order, status=BaggagePurchaseStatus.VOIDED).count(), 1)
