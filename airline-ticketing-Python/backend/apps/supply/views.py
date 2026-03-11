from __future__ import annotations

from rest_framework.permissions import AllowAny

from apps.supply.models import Aircraft, Airport, Flight, FlightInstance, Route, SeatLayout
from apps.supply.serializers import (
    AircraftSerializer,
    AirportSerializer,
    FlightInstanceSerializer,
    FlightSerializer,
    RouteSerializer,
    SeatLayoutSerializer,
)
from core.viewsets import EnvelopeModelViewSet


class AirportViewSet(EnvelopeModelViewSet):
    queryset = Airport.objects.all().order_by("iata_code")
    serializer_class = AirportSerializer
    permission_classes = [AllowAny]
    pagination_class = None


class RouteViewSet(EnvelopeModelViewSet):
    queryset = Route.objects.select_related("origin", "destination").all().order_by("id")
    serializer_class = RouteSerializer
    permission_classes = [AllowAny]
    pagination_class = None


class AircraftViewSet(EnvelopeModelViewSet):
    queryset = Aircraft.objects.all().order_by("code")
    serializer_class = AircraftSerializer
    permission_classes = [AllowAny]
    pagination_class = None


class SeatLayoutViewSet(EnvelopeModelViewSet):
    queryset = SeatLayout.objects.select_related("aircraft").all().order_by("aircraft_id", "row_number", "seat_letter")
    serializer_class = SeatLayoutSerializer
    permission_classes = [AllowAny]
    pagination_class = None


class FlightViewSet(EnvelopeModelViewSet):
    queryset = Flight.objects.select_related("route__origin", "route__destination", "aircraft").all().order_by("airline_code", "flight_no")
    serializer_class = FlightSerializer
    permission_classes = [AllowAny]
    pagination_class = None


class FlightInstanceViewSet(EnvelopeModelViewSet):
    queryset = FlightInstance.objects.select_related("flight__route__origin", "flight__route__destination").all().order_by("-departure_date")
    serializer_class = FlightInstanceSerializer
    permission_classes = [AllowAny]
    pagination_class = None

