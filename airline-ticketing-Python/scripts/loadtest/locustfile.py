from __future__ import annotations

import os
import random
import time
from datetime import date, timedelta
from typing import Any
from uuid import uuid4

from locust import HttpUser, LoadTestShape, between, task


ROUTES = [
    tuple(item.split("-", 1))
    for item in (os.getenv("LOCUST_ROUTE_MATRIX") or "SFO-LAX,LAX-SFO,SFO-SEA,JFK-LAX,PVG-HND").split(",")
    if "-" in item
]
DEFAULT_DAYS_AHEAD_MIN = int(os.getenv("LOCUST_DEPARTURE_DAYS_AHEAD_MIN", "1"))
DEFAULT_DAYS_AHEAD_MAX = int(os.getenv("LOCUST_DEPARTURE_DAYS_AHEAD_MAX", "10"))
DEFAULT_CABIN_CLASS = os.getenv("LOCUST_CABIN_CLASS", "ECONOMY")
TEST_CHANNEL = os.getenv("LOCUST_CHANNEL", "ONLINE")


def _today_offset(days: int) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


class AirlineBaseUser(HttpUser):
    wait_time = between(1, 3)
    abstract = True

    def on_start(self):
        self.mobile = self._generate_mobile()
        self.contact_name = f"LocustUser{self.mobile[-4:]}"
        self.id_card = f"LOCUST{self.mobile[-10:]}"
        self.token = ""
        self.passenger_id: int | None = None
        self.login()
        self.ensure_passenger()

    def _generate_mobile(self) -> str:
        suffix = f"{random.randint(0, 99999999):08d}"
        return f"139{suffix}"

    def login(self):
        self.client.post(
            "/member/member/send-code",
            json={"mobile": self.mobile},
            name="member.send_code",
        )
        with self.client.post(
            "/member/member/login",
            json={"mobile": self.mobile, "code": "123456"},
            catch_response=True,
            name="member.login",
        ) as response:
            try:
                payload = response.json().get("content") or {}
                token = payload.get("token") or ""
                if not token:
                    response.failure("missing token in login response")
                    return
                self.token = token
                self.client.headers.update({"token": token})
                response.success()
            except Exception as exc:
                response.failure(f"login parse failed: {exc}")

    def ensure_passenger(self):
        with self.client.get(
            "/member/passenger/query-mine",
            catch_response=True,
            name="member.passenger.query_mine",
        ) as response:
            try:
                passengers = response.json().get("content") or []
            except Exception as exc:
                response.failure(f"passenger list parse failed: {exc}")
                return
            if passengers:
                self.passenger_id = int(passengers[0]["id"])
                response.success()
                return
            response.success()

        with self.client.post(
            "/member/passenger/save",
            json={
                "name": self.contact_name,
                "id_card": self.id_card,
                "passenger_type": "ADULT",
            },
            catch_response=True,
            name="member.passenger.save",
        ) as response:
            if response.status_code >= 400:
                response.failure(f"passenger save failed: {response.text}")
                return
            response.success()
        with self.client.get(
            "/member/passenger/query-mine",
            catch_response=True,
            name="member.passenger.query_mine",
        ) as response:
            passengers = response.json().get("content") or []
            if not passengers:
                response.failure("passenger list still empty after save")
                return
            self.passenger_id = int(passengers[0]["id"])
            response.success()

    def random_route_and_date(self) -> tuple[str, str, str]:
        origin, destination = random.choice(ROUTES)
        days = random.randint(DEFAULT_DAYS_AHEAD_MIN, DEFAULT_DAYS_AHEAD_MAX)
        return origin, destination, _today_offset(days)

    def search_flights(self) -> list[dict[str, Any]]:
        origin, destination, departure_date = self.random_route_and_date()
        with self.client.get(
            "/business/api/v1/search/flights/",
            params={
                "origin": origin,
                "destination": destination,
                "departure_date": departure_date,
                "page": 1,
                "page_size": 20,
                "sort": "departure_time",
            },
            catch_response=True,
            name="shopping.search_flights",
        ) as response:
            try:
                items = (response.json().get("content") or {}).get("items") or []
            except Exception as exc:
                response.failure(f"search parse failed: {exc}")
                return []
            if not items:
                response.failure("no flights returned for current route/date")
                return []
            response.success()
            return items

    def quote_offer(self, flight_instance_id: int, cabin_class: str = DEFAULT_CABIN_CLASS) -> dict[str, Any] | None:
        with self.client.post(
            "/business/api/v1/offers/quote/",
            json={
                "flight_instance_id": int(flight_instance_id),
                "cabin_class": cabin_class,
                "adult_count": 1,
                "child_count": 0,
                "infant_count": 0,
                "checked_baggage_pieces": 0,
                "seat_selection_requested": False,
            },
            catch_response=True,
            name="offers.quote_offer",
        ) as response:
            try:
                payload = response.json().get("content") or {}
            except Exception as exc:
                response.failure(f"offer parse failed: {exc}")
                return None
            if not payload.get("offer_id"):
                response.failure("offer_id missing")
                return None
            response.success()
            return payload

    def create_hold(self, offer_id: str) -> dict[str, Any] | None:
        with self.client.post(
            "/business/api/v1/holds/",
            json={"offer_id": offer_id},
            catch_response=True,
            name="inventory.create_hold",
        ) as response:
            try:
                payload = response.json().get("content") or {}
            except Exception as exc:
                response.failure(f"hold parse failed: {exc}")
                return None
            if not payload.get("hold_id"):
                response.failure("hold_id missing")
                return None
            response.success()
            return payload

    def create_order(self, hold_id: str) -> dict[str, Any] | None:
        if not self.passenger_id:
            return None
        with self.client.post(
            "/business/api/v1/orders/",
            json={
                "hold_id": hold_id,
                "passenger_ids": [self.passenger_id],
                "contact_name": self.contact_name,
                "contact_mobile": self.mobile,
                "idempotency_key": f"locust-{uuid4().hex}",
            },
            catch_response=True,
            name="orders.create_order",
        ) as response:
            try:
                content = response.json().get("content") or {}
                order = content.get("order") or {}
            except Exception as exc:
                response.failure(f"order parse failed: {exc}")
                return None
            if not order.get("order_no"):
                response.failure("order_no missing")
                return None
            response.success()
            return content

    def create_payment_intent(self, order_no: str) -> dict[str, Any] | None:
        with self.client.post(
            "/business/api/v1/payments/intents/",
            json={"order_no": order_no, "provider": "MOCK_PAY"},
            catch_response=True,
            name="orders.create_payment_intent",
        ) as response:
            try:
                payload = response.json().get("content") or {}
            except Exception as exc:
                response.failure(f"payment intent parse failed: {exc}")
                return None
            if not (payload.get("payment") or {}).get("payment_reference"):
                response.failure("payment_reference missing")
                return None
            response.success()
            return payload

    def submit_payment_webhook(self, intent_payload: dict[str, Any]) -> dict[str, Any] | None:
        mock_payload = dict(intent_payload.get("mock_payment_payload") or {})
        if not mock_payload:
            return None
        with self.client.post(
            "/business/api/v1/payments/webhook/",
            json=mock_payload,
            catch_response=True,
            name="orders.payment_webhook",
        ) as response:
            try:
                payload = response.json().get("content") or {}
            except Exception as exc:
                response.failure(f"payment webhook parse failed: {exc}")
                return None
            if not (payload.get("order") or {}).get("order_no"):
                response.failure("payment webhook missing order")
                return None
            response.success()
            return payload

    def wait_for_ticketed_order(self, order_no: str, retries: int = 8, sleep_seconds: float = 0.75) -> dict[str, Any] | None:
        for _ in range(retries):
            with self.client.get(
                f"/business/api/v1/orders/{order_no}/",
                catch_response=True,
                name="orders.order_detail",
            ) as response:
                try:
                    payload = response.json().get("content") or {}
                except Exception as exc:
                    response.failure(f"order detail parse failed: {exc}")
                    return None
                status = payload.get("status")
                if status == "TICKETED":
                    response.success()
                    return payload
                response.success()
            time.sleep(sleep_seconds)
        return None

    def journey_smoke(self, order_no: str):
        self.client.get(
            f"/business/api/v1/orders/{order_no}/journey/",
            name="journey.overview",
        )
        self.client.get(
            f"/business/api/v1/orders/{order_no}/seat-map/",
            name="journey.seat_map",
        )
        if self.passenger_id:
            self.client.post(
                f"/business/api/v1/orders/{order_no}/baggage-quote/",
                json={"order_passenger_id": self.passenger_id, "pieces": 1, "total_weight_kg": "18.0"},
                name="journey.baggage_quote",
            )
        self.client.post(
            f"/business/api/v1/orders/{order_no}/checkin-eligibility/",
            json={},
            name="journey.checkin_eligibility",
        )


class SearchAndOfferUser(AirlineBaseUser):
    weight = 6

    @task
    def search_then_quote(self):
        items = self.search_flights()
        if not items:
            return
        chosen = random.choice(items)
        self.quote_offer(int(chosen["flight_instance_id"]))


class BookingFlowUser(AirlineBaseUser):
    weight = 3

    @task
    def end_to_end_booking(self):
        items = self.search_flights()
        if not items:
            return
        chosen = random.choice(items)
        offer = self.quote_offer(int(chosen["flight_instance_id"]))
        if not offer:
            return
        hold = self.create_hold(offer["offer_id"])
        if not hold:
            return
        order_result = self.create_order(hold["hold_id"])
        if not order_result:
            return
        order_no = (order_result.get("order") or {}).get("order_no")
        if not order_no:
            return
        intent = self.create_payment_intent(order_no)
        if not intent:
            return
        self.submit_payment_webhook(intent)


class BookingAndJourneyUser(AirlineBaseUser):
    weight = 1

    @task
    def booking_then_journey(self):
        items = self.search_flights()
        if not items:
            return
        chosen = random.choice(items)
        offer = self.quote_offer(int(chosen["flight_instance_id"]))
        if not offer:
            return
        hold = self.create_hold(offer["offer_id"])
        if not hold:
            return
        order_result = self.create_order(hold["hold_id"])
        if not order_result:
            return
        order_no = (order_result.get("order") or {}).get("order_no")
        if not order_no:
            return
        intent = self.create_payment_intent(order_no)
        if not intent:
            return
        self.submit_payment_webhook(intent)
        if self.wait_for_ticketed_order(order_no):
            self.journey_smoke(order_no)


class Milestone9RampShape(LoadTestShape):
    stages = [
        {"duration": 60, "users": 10, "spawn_rate": 2},
        {"duration": 180, "users": 40, "spawn_rate": 5},
        {"duration": 360, "users": 80, "spawn_rate": 8},
        {"duration": 480, "users": 20, "spawn_rate": 4},
    ]

    def tick(self):
        run_time = self.get_run_time()
        for stage in self.stages:
            if run_time < stage["duration"]:
                return stage["users"], stage["spawn_rate"]
        return None
