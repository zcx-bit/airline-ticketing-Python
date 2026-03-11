from __future__ import annotations

from datetime import date, time, timedelta

from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from apps.supply.models import Aircraft, Airport, Flight, FlightInstance, Route
from core.cache_version import get_cache_version


class FlightSearchApiTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()

        self.sfo = Airport.objects.create(
            iata_code="SFO",
            name="San Francisco International Airport",
            city="San Francisco",
            country="US",
            timezone="America/Los_Angeles",
        )
        self.lax = Airport.objects.create(
            iata_code="LAX",
            name="Los Angeles International Airport",
            city="Los Angeles",
            country="US",
            timezone="America/Los_Angeles",
        )
        self.route = Route.objects.create(origin=self.sfo, destination=self.lax, distance_km=543)
        self.aircraft = Aircraft.objects.create(
            code="A320",
            manufacturer="Airbus",
            model="A320-200",
            seat_capacity=180,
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
        self.departure_date = date.today() + timedelta(days=3)
        self.instance = FlightInstance.objects.create(flight=self.flight, departure_date=self.departure_date)

    def test_search_returns_result_and_uses_cache(self):
        url = "/business/api/v1/search/flights/"
        params = {
            "origin": "SFO",
            "destination": "LAX",
            "departure_date": self.departure_date.isoformat(),
        }

        first = self.client.get(url, params)
        self.assertEqual(first.status_code, 200)
        self.assertTrue(first.data["success"])
        self.assertEqual(first.data["content"]["meta"]["cache"]["hit"], False)
        self.assertEqual(len(first.data["content"]["items"]), 1)
        self.assertEqual(first.data["content"]["items"][0]["flight_no"], "1001")

        second = self.client.get(url, params)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.data["content"]["meta"]["cache"]["hit"], True)
        self.assertEqual(len(second.data["content"]["items"]), 1)

    def test_supply_change_bumps_search_cache_version(self):
        before = get_cache_version("flight_search")
        self.flight.scheduled_departure_time = time(9, 0)
        self.flight.save()
        after = get_cache_version("flight_search")
        self.assertGreater(after, before)

    def test_landing_returns_airports_and_routes(self):
        response = self.client.get('/business/api/v1/home/landing/')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data['success'])
        self.assertGreaterEqual(len(response.data['content']['airports']), 2)
        self.assertGreaterEqual(len(response.data['content']['popular_routes']), 1)
