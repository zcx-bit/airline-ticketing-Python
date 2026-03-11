from __future__ import annotations

from datetime import date, time, timedelta
from decimal import Decimal

from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.inventory.services import InventoryReadService
from apps.member.models import Member, Passenger, PassengerType
from apps.orders.models import Order, OrderStatus, TicketStatus
from apps.servicing.models import FareRuleProfile, ServiceRecord, ServiceType
from apps.supply.models import Aircraft, Airport, CabinClass, Flight, FlightInstance, Route, SeatLayout
from core.jwt_utils import create_token


@override_settings(
    HOLD_BACKEND="local",
    HOLD_TTL_SECONDS=180,
    CELERY_TASK_ALWAYS_EAGER=True,
    CELERY_TASK_EAGER_PROPAGATES=True,
    ORDER_TICKETING_INLINE_FALLBACK=True,
)
class ServicingApiTests(TestCase):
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

        self.origin = Airport.objects.create(iata_code="SHA", name="Shanghai", city="Shanghai", country="CN", timezone="Asia/Shanghai")
        self.destination = Airport.objects.create(iata_code="PEK", name="Beijing", city="Beijing", country="CN", timezone="Asia/Shanghai")
        self.alt_destination = Airport.objects.create(iata_code="CAN", name="Guangzhou", city="Guangzhou", country="CN", timezone="Asia/Shanghai")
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
        self.alt_route = Route.objects.create(
            origin=self.origin,
            destination=self.alt_destination,
            distance_km=1210,
            base_fare_per_km=Decimal("0.760"),
            market_multiplier=Decimal("1.100"),
            directional_bias_multiplier=Decimal("1.000"),
            base_airport_fee=Decimal("60.00"),
            fuel_surcharge=Decimal("55.00"),
        )
        self.aircraft = Aircraft.objects.create(code="TEST321", manufacturer="Airbus", model="A321", seat_capacity=8)
        SeatLayout.objects.bulk_create(
            [
                SeatLayout(aircraft=self.aircraft, cabin_class=CabinClass.ECONOMY, row_number=1, seat_letter=seat)
                for seat in ["A", "B", "C", "D", "E", "F", "G", "H"]
            ]
        )
        self.flight = Flight.objects.create(
            airline_code="OA",
            flight_no="5001",
            route=self.route,
            aircraft=self.aircraft,
            scheduled_departure_time=time(9, 0),
            scheduled_arrival_time=time(11, 0),
            days_of_week="1111111",
            active=True,
        )
        self.alt_flight = Flight.objects.create(
            airline_code="OA",
            flight_no="5002",
            route=self.alt_route,
            aircraft=self.aircraft,
            scheduled_departure_time=time(15, 0),
            scheduled_arrival_time=time(17, 30),
            days_of_week="1111111",
            active=True,
        )
        self.instance = FlightInstance.objects.create(flight=self.flight, departure_date=date.today() + timedelta(days=6))
        self.alt_instance = FlightInstance.objects.create(flight=self.alt_flight, departure_date=date.today() + timedelta(days=8))

        FareRuleProfile.objects.create(
            code="ECO_ROUTE_SHA_PEK",
            name="SHA-PEK Economy Route Override",
            route=self.route,
            cabin_class=CabinClass.ECONOMY,
            priority=200,
            refund_fee_rate_before_48h=Decimal("0.1200"),
            refund_fee_rate_within_48h=Decimal("0.2500"),
            change_fee_before_24h=Decimal("80.00"),
            change_fee_within_24h=Decimal("160.00"),
        )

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

    def _ticket_order(self) -> Order:
        offer = self._quote_offer(flight_instance_id=self.instance.id)
        hold = self._create_hold(offer["offer_id"])
        order_resp = self.client.post(
            "/business/api/v1/orders/",
            {
                "hold_id": hold["hold_id"],
                "passenger_ids": [self.passenger1.id, self.passenger2.id],
                "contact_name": "Alice Zhang",
                "contact_mobile": self.member.mobile,
                "idempotency_key": "order-servicing-base",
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

    def test_refund_quote_and_submit_partial(self):
        order = self._ticket_order()
        quote_resp = self.client.post(
            f"/business/api/v1/orders/{order.order_no}/refund-quote/",
            {"passenger_ids": [order.passengers.first().id]},
            format="json",
        )
        self.assertEqual(quote_resp.status_code, 200)
        quote = quote_resp.data["content"]
        self.assertEqual(quote["service_type"], ServiceType.REFUND)
        self.assertEqual(len(quote["selected_passengers"]), 1)
        self.assertEqual(quote["fare_rules_snapshot"]["profile_code"], "ECO_ROUTE_SHA_PEK")

        submit_resp = self.client.post(
            f"/business/api/v1/orders/{order.order_no}/refund-submit/",
            {"passenger_ids": [order.passengers.first().id], "idempotency_key": "refund-1"},
            format="json",
        )
        self.assertEqual(submit_resp.status_code, 201)
        order.refresh_from_db()
        self.assertEqual(order.status, OrderStatus.PARTIALLY_REFUNDED)
        self.assertEqual(order.tickets.filter(status=TicketStatus.REFUNDED).count(), 1)
        self.assertEqual(ServiceRecord.objects.filter(order=order, service_type=ServiceType.REFUND).count(), 1)
        snapshot = InventoryReadService.snapshot_for_instance(
            flight_instance=self.instance,
            cabin_class=CabinClass.ECONOMY,
            cabin_capacity=8,
        )
        self.assertEqual(snapshot.confirmed_count, 1)

    def test_change_quote_and_submit_creates_derived_order(self):
        order = self._ticket_order()
        target_offer = self._quote_offer(flight_instance_id=self.alt_instance.id)

        quote_resp = self.client.post(
            f"/business/api/v1/orders/{order.order_no}/change-quote/",
            {"new_offer_id": target_offer["offer_id"]},
            format="json",
        )
        self.assertEqual(quote_resp.status_code, 200)
        change_quote = quote_resp.data["content"]
        self.assertEqual(change_quote["service_type"], ServiceType.CHANGE)
        self.assertEqual(change_quote["target"]["flight"]["flight_instance_id"], self.alt_instance.id)

        target_hold = self._create_hold(target_offer["offer_id"])
        with self.captureOnCommitCallbacks(execute=True):
            submit_resp = self.client.post(
                f"/business/api/v1/orders/{order.order_no}/change-submit/",
                {"new_hold_id": target_hold["hold_id"], "idempotency_key": "change-1"},
                format="json",
            )
        self.assertEqual(submit_resp.status_code, 201)
        payload = submit_resp.data["content"]
        order.refresh_from_db()
        self.assertEqual(order.status, OrderStatus.EXCHANGED)
        self.assertEqual(order.tickets.filter(status=TicketStatus.EXCHANGED).count(), 2)
        self.assertTrue(payload["target_order"]["source_order_no"] == order.order_no)
        new_order = Order.objects.get(order_no=payload["target_order"]["order_no"])
        self.assertEqual(new_order.status, OrderStatus.TICKETED)
        self.assertEqual(new_order.tickets.filter(status=TicketStatus.ISSUED).count(), 2)
        self.assertEqual(ServiceRecord.objects.filter(order=order, service_type=ServiceType.CHANGE).count(), 1)

        old_snapshot = InventoryReadService.snapshot_for_instance(
            flight_instance=self.instance,
            cabin_class=CabinClass.ECONOMY,
            cabin_capacity=8,
        )
        new_snapshot = InventoryReadService.snapshot_for_instance(
            flight_instance=self.alt_instance,
            cabin_class=CabinClass.ECONOMY,
            cabin_capacity=8,
        )
        self.assertEqual(old_snapshot.confirmed_count, 0)
        self.assertEqual(new_snapshot.confirmed_count, 2)
