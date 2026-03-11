from django.test import TestCase

from apps.supply.models import Aircraft, Airport, Route, SeatLayout
from apps.supply.serializers import AircraftSerializer, AirportSerializer, FlightSerializer, RouteSerializer


class SupplySerializerTests(TestCase):
    def test_airport_serializer_normalizes_iata_and_name(self):
        serializer = AirportSerializer(data={
            "iata_code": " sfo ",
            "name": " San Francisco International Airport ",
            "city": " San Francisco ",
            "country": " United States ",
            "timezone": " America/Los_Angeles ",
        })

        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(serializer.validated_data["iata_code"], "SFO")
        self.assertEqual(serializer.validated_data["name"], "San Francisco International Airport")
        self.assertEqual(serializer.validated_data["city"], "San Francisco")

    def test_route_serializer_rejects_same_origin_and_destination(self):
        airport = Airport.objects.create(iata_code="PVG", name="Shanghai Pudong")
        serializer = RouteSerializer(data={
            "origin": airport.id,
            "destination": airport.id,
            "distance_km": 0,
            "active": True,
        })

        self.assertFalse(serializer.is_valid())
        self.assertIn("non_field_errors", serializer.errors)

    def test_aircraft_and_flight_serializer_normalize_codes_and_mask(self):
        origin = Airport.objects.create(iata_code="SHA", name="Shanghai Hongqiao")
        destination = Airport.objects.create(iata_code="PEK", name="Beijing Capital")
        route = Route.objects.create(origin=origin, destination=destination, distance_km=1084)
        aircraft = Aircraft.objects.create(code="A321", manufacturer="Airbus", model="A321")

        aircraft_serializer = AircraftSerializer(data={
            "code": " a321mix ",
            "manufacturer": " Airbus ",
            "model": " A321neo ",
            "seat_capacity": 180,
        })
        self.assertTrue(aircraft_serializer.is_valid(), aircraft_serializer.errors)
        self.assertEqual(aircraft_serializer.validated_data["code"], "A321MIX")
        created_aircraft = aircraft_serializer.save()
        self.assertEqual(SeatLayout.objects.filter(aircraft=created_aircraft).count(), 180)

        flight_serializer = FlightSerializer(data={
            "airline_code": " oa ",
            "flight_no": " 1001 ",
            "route": route.id,
            "aircraft": aircraft.id,
            "scheduled_departure_time": "08:00:00",
            "scheduled_arrival_time": "10:30:00",
            "days_of_week": "1111111",
            "active": True,
        })
        self.assertTrue(flight_serializer.is_valid(), flight_serializer.errors)
        self.assertEqual(flight_serializer.validated_data["airline_code"], "OA")
        self.assertEqual(flight_serializer.validated_data["flight_no"], "1001")

        invalid_mask_serializer = FlightSerializer(data={
            "airline_code": "OA",
            "flight_no": "1002",
            "route": route.id,
            "aircraft": aircraft.id,
            "scheduled_departure_time": "08:00:00",
            "scheduled_arrival_time": "10:30:00",
            "days_of_week": "ABC",
            "active": True,
        })
        self.assertFalse(invalid_mask_serializer.is_valid())
        self.assertIn("days_of_week", invalid_mask_serializer.errors)
