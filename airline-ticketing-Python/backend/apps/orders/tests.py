from __future__ import annotations

from datetime import date, time, timedelta
from decimal import Decimal

from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.inventory.services import InventoryReadService
from apps.member.models import Member, Passenger, PassengerType
from apps.offers.services import OfferQuoteService
from apps.orders.models import Order, OrderStatus, PaymentRecord, PaymentStatus
from apps.supply.models import Aircraft, Airport, CabinClass, Flight, FlightInstance, Route, SeatLayout
from core.jwt_utils import create_token


@override_settings(
    HOLD_BACKEND="local",
    HOLD_TTL_SECONDS=180,
    CELERY_TASK_ALWAYS_EAGER=True,
    CELERY_TASK_EAGER_PROPAGATES=True,
    ORDER_TICKETING_INLINE_FALLBACK=True,
)
class OrderPaymentTicketingApiTests(TestCase):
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
        self.aircraft = Aircraft.objects.create(code="TEST320", manufacturer="Airbus", model="A320", seat_capacity=6)
        SeatLayout.objects.bulk_create(
            [
                SeatLayout(
                    aircraft=self.aircraft,
                    cabin_class=CabinClass.ECONOMY,
                    row_number=1,
                    seat_letter=seat,
                )
                for seat in ["A", "B", "C", "D", "E", "F"]
            ]
        )
        self.flight = Flight.objects.create(
            airline_code="OA",
            flight_no="4001",
            route=self.route,
            aircraft=self.aircraft,
            scheduled_departure_time=time(9, 10),
            scheduled_arrival_time=time(11, 15),
            days_of_week="1111111",
            active=True,
        )
        self.instance = FlightInstance.objects.create(
            flight=self.flight,
            departure_date=date.today() + timedelta(days=6),
        )

    def _quote_offer(self, *, adult_count: int) -> dict:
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

    def _create_hold(self, offer_id: str) -> dict:
        response = self.client.post("/business/api/v1/holds/", {"offer_id": offer_id}, format="json")
        self.assertEqual(response.status_code, 201)
        return response.data["content"]

    def _create_order(self, *, hold_id: str, passenger_ids: list[int], idempotency_key: str = "idem-order-1") -> dict:
        response = self.client.post(
            "/business/api/v1/orders/",
            {
                "hold_id": hold_id,
                "passenger_ids": passenger_ids,
                "contact_name": "Alice Zhang",
                "contact_mobile": self.member.mobile,
                "idempotency_key": idempotency_key,
            },
            format="json",
        )
        self.assertIn(response.status_code, {200, 201})
        return response.data["content"]

    def test_create_order_with_idempotency_key(self):
        offer = self._quote_offer(adult_count=2)
        hold = self._create_hold(offer["offer_id"])

        first = self._create_order(
            hold_id=hold["hold_id"],
            passenger_ids=[self.passenger1.id, self.passenger2.id],
            idempotency_key="idem-order-create-1",
        )
        self.assertTrue(first["created"])
        order_no = first["order"]["order_no"]
        self.assertEqual(first["order"]["counts"]["seated_travelers"], 2)

        second = self._create_order(
            hold_id=hold["hold_id"],
            passenger_ids=[self.passenger1.id, self.passenger2.id],
            idempotency_key="idem-order-create-1",
        )
        self.assertFalse(second["created"])
        self.assertTrue(second["idempotent_replay"])
        self.assertEqual(second["order"]["order_no"], order_no)
        self.assertEqual(Order.objects.count(), 1)

    def test_payment_success_webhook_triggers_ticketing(self):
        offer = self._quote_offer(adult_count=2)
        hold = self._create_hold(offer["offer_id"])
        order_result = self._create_order(
            hold_id=hold["hold_id"],
            passenger_ids=[self.passenger1.id, self.passenger2.id],
            idempotency_key="idem-order-pay-1",
        )
        order_no = order_result["order"]["order_no"]

        intent_resp = self.client.post(
            "/business/api/v1/payments/intents/",
            {"order_no": order_no, "provider": "MOCK_PAY"},
            format="json",
        )
        self.assertEqual(intent_resp.status_code, 201)
        intent = intent_resp.data["content"]
        webhook_payload = dict(intent["mock_payment_payload"])

        with self.captureOnCommitCallbacks(execute=True):
            webhook_resp = self.client.post(
                "/business/api/v1/payments/webhook/",
                webhook_payload,
                format="json",
            )
        self.assertEqual(webhook_resp.status_code, 200)
        self.assertTrue(webhook_resp.data["content"]["event_applied"])

        order = Order.objects.get(order_no=order_no)
        payment = PaymentRecord.objects.get(order=order)
        self.assertEqual(payment.status, PaymentStatus.SUCCEEDED)
        self.assertEqual(order.status, OrderStatus.TICKETED)
        self.assertIsNotNone(order.payment_succeeded_at)
        self.assertIsNotNone(order.inventory_confirmed_at)
        self.assertIsNotNone(order.ticketed_at)
        self.assertEqual(order.tickets.count(), 2)

        snapshot = InventoryReadService.snapshot_for_instance(
            flight_instance=self.instance,
            cabin_class=CabinClass.ECONOMY,
            cabin_capacity=6,
        )
        self.assertEqual(snapshot.confirmed_count, 2)
        self.assertEqual(snapshot.held_count, 0)
        self.assertEqual(snapshot.available, 4)

    def test_duplicate_payment_webhook_is_idempotent(self):
        offer = self._quote_offer(adult_count=1)
        hold = self._create_hold(offer["offer_id"])
        order_result = self._create_order(
            hold_id=hold["hold_id"],
            passenger_ids=[self.passenger1.id],
            idempotency_key="idem-order-pay-dup",
        )
        order_no = order_result["order"]["order_no"]
        intent_resp = self.client.post(
            "/business/api/v1/payments/intents/",
            {"order_no": order_no, "provider": "MOCK_PAY"},
            format="json",
        )
        webhook_payload = dict(intent_resp.data["content"]["mock_payment_payload"])

        with self.captureOnCommitCallbacks(execute=True):
            first_resp = self.client.post(
                "/business/api/v1/payments/webhook/",
                webhook_payload,
                format="json",
            )
        self.assertEqual(first_resp.status_code, 200)

        second_resp = self.client.post(
            "/business/api/v1/payments/webhook/",
            webhook_payload,
            format="json",
        )
        self.assertEqual(second_resp.status_code, 200)
        self.assertTrue(second_resp.data["content"]["idempotent_replay"])

        order = Order.objects.get(order_no=order_no)
        self.assertEqual(order.status, OrderStatus.TICKETED)
        self.assertEqual(order.tickets.count(), 1)

    def test_order_summary_contains_actions(self):
        offer = self._quote_offer(adult_count=1)
        hold = self._create_hold(offer["offer_id"])
        order_result = self._create_order(
            hold_id=hold["hold_id"],
            passenger_ids=[self.passenger1.id],
            idempotency_key="idem-order-summary-1",
        )
        order_no = order_result["order"]["order_no"]

        response = self.client.get(f"/business/api/v1/orders/{order_no}/summary/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['success'])
        self.assertIn('available_actions', response.data['content'])
        self.assertFalse(response.data['content']['available_actions']['can_enter_journey'])
