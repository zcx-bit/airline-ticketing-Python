from __future__ import annotations

from datetime import date, time, timedelta
from decimal import Decimal

from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.member.models import Member, Passenger, PassengerType
from apps.orders.models import Order, OrderStatus
from apps.supply.models import Aircraft, Airport, CabinClass, Flight, FlightInstance, Route, SeatLayout
from core.jwt_utils import create_token


@override_settings(
    HOLD_BACKEND="local",
    HOLD_TTL_SECONDS=180,
    CELERY_TASK_ALWAYS_EAGER=True,
    CELERY_TASK_EAGER_PROPAGATES=True,
    ORDER_TICKETING_INLINE_FALLBACK=True,
)
class AgentWorkflowApiTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.member = Member.objects.create(mobile="13900000000")
        self.client.credentials(HTTP_TOKEN=create_token(member_id=self.member.id, mobile=self.member.mobile))
        self.passenger1 = Passenger.objects.create(
            member=self.member,
            name="Alice Zhang",
            id_card="ID2001",
            passenger_type=PassengerType.ADULT,
        )
        self.passenger2 = Passenger.objects.create(
            member=self.member,
            name="Bob Li",
            id_card="ID2002",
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
        self.aircraft = Aircraft.objects.create(code="AG320", manufacturer="Airbus", model="A320", seat_capacity=12)
        layouts = []
        for row in range(1, 3):
            for seat in ["A", "C", "D", "F"]:
                layouts.append(
                    SeatLayout(
                        aircraft=self.aircraft,
                        cabin_class=CabinClass.BUSINESS if row == 1 else CabinClass.ECONOMY,
                        row_number=row,
                        seat_letter=seat,
                        seat_type="STANDARD",
                    )
                )
        for row in range(10, 12):
            for seat in ["A", "B", "C", "D"]:
                layouts.append(
                    SeatLayout(
                        aircraft=self.aircraft,
                        cabin_class=CabinClass.ECONOMY,
                        row_number=row,
                        seat_letter=seat,
                        seat_type="STANDARD",
                    )
                )
        SeatLayout.objects.bulk_create(layouts)
        self.flight = Flight.objects.create(
            airline_code="OA",
            flight_no="8001",
            route=self.route,
            aircraft=self.aircraft,
            scheduled_departure_time=time(9, 0),
            scheduled_arrival_time=time(11, 5),
            days_of_week="1111111",
            active=True,
        )
        self.instance = FlightInstance.objects.create(
            flight=self.flight,
            departure_date=date.today() + timedelta(days=5),
        )

    def _create_agent_session(self) -> dict:
        response = self.client.post("/business/api/v1/agent/sessions/", {"title": "Agent Demo"}, format="json")
        self.assertEqual(response.status_code, 200)
        return response.data["content"]

    def _run_agent(self, session_id: str, *, message: str = "", tool_name: str | None = None, tool_args: dict | None = None) -> dict:
        payload = {"message": message}
        if tool_name:
            payload["tool_name"] = tool_name
        if tool_args is not None:
            payload["tool_args"] = tool_args
        response = self.client.post(f"/business/api/v1/agent/sessions/{session_id}/runs/", payload, format="json")
        self.assertEqual(response.status_code, 200)
        return response.data["content"]

    def _confirm_agent_run(self, session_id: str, run_id: str, confirmed: bool = True) -> dict:
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                f"/business/api/v1/agent/sessions/{session_id}/runs/{run_id}/confirm/",
                {"confirmed": confirmed},
                format="json",
            )
        self.assertEqual(response.status_code, 200)
        return response.data["content"]

    def _bootstrap_ticketed_order(self, session_id: str) -> str:
        quote_run = self._run_agent(
            session_id,
            tool_name="quote_offer",
            tool_args={
                "flight_instance_id": self.instance.id,
                "cabin_class": CabinClass.ECONOMY,
                "adult_count": 2,
                "child_count": 0,
                "infant_count": 0,
                "checked_baggage_pieces": 0,
                "include_seat_selection": False,
            },
        )
        offer_id = quote_run["result_payload"]["offer_id"]

        hold_run = self._run_agent(session_id, tool_name="create_hold", tool_args={"offer_id": offer_id})
        self.assertEqual(hold_run["status"], "PENDING_CONFIRMATION")
        hold_confirmed = self._confirm_agent_run(session_id, hold_run["run_id"])
        hold_id = hold_confirmed["result_payload"]["hold_id"]

        order_run = self._run_agent(
            session_id,
            tool_name="create_order",
            tool_args={
                "hold_id": hold_id,
                "passenger_ids": [self.passenger1.id, self.passenger2.id],
                "contact_name": "Alice Zhang",
                "contact_mobile": self.member.mobile,
                "idempotency_key": "agent-order-1",
            },
        )
        self.assertEqual(order_run["status"], "PENDING_CONFIRMATION")
        order_confirmed = self._confirm_agent_run(session_id, order_run["run_id"])
        order_no = order_confirmed["result_payload"]["order"]["order_no"]

        intent_run = self._run_agent(session_id, tool_name="create_payment_intent", tool_args={"order_no": order_no})
        self.assertEqual(intent_run["status"], "COMPLETED")
        payment_run = self._run_agent(session_id, tool_name="submit_payment_webhook", tool_args={"order_no": order_no})
        self.assertEqual(payment_run["status"], "PENDING_CONFIRMATION")
        payment_confirmed = self._confirm_agent_run(session_id, payment_run["run_id"])
        self.assertEqual(payment_confirmed["status"], "COMPLETED")
        self.assertEqual(Order.objects.get(order_no=order_no).status, OrderStatus.TICKETED)
        return order_no

    def test_agent_tools_endpoint_lists_required_tools(self):
        response = self.client.get("/business/api/v1/agent/tools/")
        self.assertEqual(response.status_code, 200)
        names = {item["name"] for item in response.data["content"]}
        for required in {
            "search_flights",
            "quote_offer",
            "create_hold",
            "create_order",
            "refund_quote",
            "refund_submit",
            "change_quote",
            "change_submit",
            "seat_map",
            "seat_select",
            "baggage_quote",
            "baggage_purchase",
            "checkin_eligibility",
            "checkin_submit",
            "pricing_preview",
        }:
            self.assertIn(required, names)

    def test_agent_can_heuristically_search_flights(self):
        session = self._create_agent_session()
        run = self._run_agent(
            str(session["session_id"]),
            message=f"帮我查一下 {self.instance.departure_date.isoformat()} SHA 到 PEK 的航班",
        )
        self.assertEqual(run["status"], "COMPLETED")
        self.assertEqual(run["selected_tool"], "search_flights")
        self.assertGreaterEqual(len(run["result_payload"]["items"]), 1)

    def test_agent_quote_hold_order_and_payment_flow(self):
        session = self._create_agent_session()
        session_id = str(session["session_id"])
        order_no = self._bootstrap_ticketed_order(session_id)
        order = Order.objects.get(order_no=order_no)
        self.assertEqual(order.status, OrderStatus.TICKETED)
        self.assertEqual(order.tickets.count(), 2)

    def test_agent_refund_quote_and_submit_flow(self):
        session = self._create_agent_session()
        session_id = str(session["session_id"])
        order_no = self._bootstrap_ticketed_order(session_id)

        refund_quote_run = self._run_agent(session_id, tool_name="refund_quote", tool_args={"order_no": order_no})
        self.assertEqual(refund_quote_run["status"], "COMPLETED")
        self.assertIn("breakdown", refund_quote_run["result_payload"])

        refund_submit_run = self._run_agent(
            session_id,
            tool_name="refund_submit",
            tool_args={"order_no": order_no, "idempotency_key": "agent-refund-1"},
        )
        self.assertEqual(refund_submit_run["status"], "PENDING_CONFIRMATION")
        refund_confirmed = self._confirm_agent_run(session_id, refund_submit_run["run_id"])
        self.assertEqual(refund_confirmed["status"], "COMPLETED")
        self.assertEqual(Order.objects.get(order_no=order_no).status, OrderStatus.REFUNDED)

    def test_agent_pricing_preview_tool(self):
        session = self._create_agent_session()
        run = self._run_agent(
            str(session["session_id"]),
            tool_name="pricing_preview",
            tool_args={
                "flight_instance_id": self.instance.id,
                "cabin_class": CabinClass.ECONOMY,
                "adult_count": 1,
                "child_count": 0,
                "infant_count": 0,
                "checked_baggage_pieces": 0,
                "include_seat_selection": False,
            },
        )
        self.assertEqual(run["status"], "COMPLETED")
        self.assertIn("inference", run["result_payload"])
