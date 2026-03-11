from __future__ import annotations

from django.db.models import Q
from rest_framework.authentication import BaseAuthentication

from apps.agent.models import AgentRun, AgentSession
from apps.agent.serializers import AgentRunSerializer, AgentSessionSerializer
from apps.journey.models import BaggagePurchase, CheckinRecord, SeatAssignment
from apps.journey.serializers import BaggagePurchaseSerializer, CheckinRecordSerializer, SeatAssignmentSerializer
from apps.ops.services import OpsOverviewService, OpsSerializer
from apps.orders.models import PaymentRecord
from apps.orders.serializers import PaymentRecordSerializer
from apps.orders.services import OrderQueryService
from apps.servicing.models import FareRuleProfile, ServiceRecord
from apps.servicing.serializers import FareRuleProfileSerializer, ServiceRecordSerializer
from apps.supply.models import Aircraft, Airport, Flight, FlightInstance, Route
from apps.supply.serializers import (
    AircraftSerializer,
    AirportSerializer,
    FlightInstanceSerializer,
    FlightSerializer,
    RouteSerializer,
)
from core.ops_auth import OpsJWTAuthentication
from core.ops_permissions import OpsReadWritePermission
from core.viewsets import EnvelopeModelViewSet, EnvelopeReadOnlyModelViewSet


class OpsManagedModelViewSet(EnvelopeModelViewSet):
    authentication_classes: list[type[BaseAuthentication]] = [OpsJWTAuthentication]
    permission_classes = [OpsReadWritePermission]
    pagination_class = None


class OpsReadOnlyViewSet(EnvelopeReadOnlyModelViewSet):
    authentication_classes: list[type[BaseAuthentication]] = [OpsJWTAuthentication]
    permission_classes = [OpsReadWritePermission]
    pagination_class = None


class OpsAirportViewSet(OpsManagedModelViewSet):
    serializer_class = AirportSerializer

    def get_queryset(self):
        queryset = Airport.objects.all().order_by("iata_code", "id")
        keyword = (self.request.query_params.get("q") or "").strip()
        if keyword:
            queryset = queryset.filter(
                Q(iata_code__icontains=keyword)
                | Q(name__icontains=keyword)
                | Q(city__icontains=keyword)
                | Q(country__icontains=keyword)
            )
        return queryset


class OpsRouteViewSet(OpsManagedModelViewSet):
    serializer_class = RouteSerializer

    def get_queryset(self):
        queryset = Route.objects.select_related("origin", "destination").order_by("origin__iata_code", "destination__iata_code", "id")
        keyword = (self.request.query_params.get("q") or "").strip()
        active = self.request.query_params.get("active")
        if keyword:
            queryset = queryset.filter(
                Q(origin__iata_code__icontains=keyword)
                | Q(destination__iata_code__icontains=keyword)
                | Q(origin__city__icontains=keyword)
                | Q(destination__city__icontains=keyword)
            )
        if active in {"true", "false"}:
            queryset = queryset.filter(active=(active == "true"))
        return queryset


class OpsAircraftViewSet(OpsManagedModelViewSet):
    serializer_class = AircraftSerializer

    def get_queryset(self):
        queryset = Aircraft.objects.all().order_by("code", "id")
        keyword = (self.request.query_params.get("q") or "").strip()
        if keyword:
            queryset = queryset.filter(
                Q(code__icontains=keyword)
                | Q(manufacturer__icontains=keyword)
                | Q(model__icontains=keyword)
            )
        return queryset


class OpsFlightViewSet(OpsManagedModelViewSet):
    serializer_class = FlightSerializer

    def get_queryset(self):
        queryset = Flight.objects.select_related("route__origin", "route__destination", "aircraft").order_by("airline_code", "flight_no", "id")
        keyword = (self.request.query_params.get("q") or "").strip()
        route_id = self.request.query_params.get("route_id")
        aircraft_id = self.request.query_params.get("aircraft_id")
        active = self.request.query_params.get("active")
        if keyword:
            queryset = queryset.filter(
                Q(airline_code__icontains=keyword)
                | Q(flight_no__icontains=keyword)
                | Q(route__origin__iata_code__icontains=keyword)
                | Q(route__destination__iata_code__icontains=keyword)
                | Q(aircraft__code__icontains=keyword)
            )
        if route_id:
            queryset = queryset.filter(route_id=route_id)
        if aircraft_id:
            queryset = queryset.filter(aircraft_id=aircraft_id)
        if active in {"true", "false"}:
            queryset = queryset.filter(active=(active == "true"))
        return queryset


class OpsFlightInstanceViewSet(OpsManagedModelViewSet):
    serializer_class = FlightInstanceSerializer

    def get_queryset(self):
        queryset = FlightInstance.objects.select_related(
            "flight",
            "flight__route",
            "flight__route__origin",
            "flight__route__destination",
        ).order_by("-departure_date", "-id")
        flight_id = self.request.query_params.get("flight_id")
        status = self.request.query_params.get("status")
        date_from = self.request.query_params.get("date_from")
        date_to = self.request.query_params.get("date_to")
        keyword = (self.request.query_params.get("q") or "").strip()
        if flight_id:
            queryset = queryset.filter(flight_id=flight_id)
        if status:
            queryset = queryset.filter(status=status)
        if date_from:
            queryset = queryset.filter(departure_date__gte=date_from)
        if date_to:
            queryset = queryset.filter(departure_date__lte=date_to)
        if keyword:
            queryset = queryset.filter(
                Q(flight__airline_code__icontains=keyword)
                | Q(flight__flight_no__icontains=keyword)
                | Q(flight__route__origin__iata_code__icontains=keyword)
                | Q(flight__route__destination__iata_code__icontains=keyword)
            )
        return queryset


class OpsFareRuleProfileViewSet(OpsManagedModelViewSet):
    serializer_class = FareRuleProfileSerializer

    def get_queryset(self):
        queryset = FareRuleProfile.objects.select_related("route", "route__origin", "route__destination").order_by("active", "priority", "id")
        keyword = (self.request.query_params.get("q") or "").strip()
        cabin_class = self.request.query_params.get("cabin_class")
        active = self.request.query_params.get("active")
        if keyword:
            queryset = queryset.filter(Q(code__icontains=keyword) | Q(name__icontains=keyword))
        if cabin_class:
            queryset = queryset.filter(cabin_class=cabin_class)
        if active in {"true", "false"}:
            queryset = queryset.filter(active=(active == "true"))
        return queryset


class OpsOrderViewSet(OpsReadOnlyViewSet):
    lookup_field = "order_no"

    def get_queryset(self):
        queryset = OrderQueryService.base_queryset()
        status = self.request.query_params.get("status") or None
        keyword = (self.request.query_params.get("keyword") or self.request.query_params.get("q") or "").strip()
        if status:
            queryset = queryset.filter(status=status)
        if keyword:
            queryset = queryset.filter(
                Q(order_no__icontains=keyword)
                | Q(booking_reference__icontains=keyword)
                | Q(member__mobile__icontains=keyword)
            )
        return queryset

    def list(self, request, *args, **kwargs):  # type: ignore[override]
        limit = min(max(int(request.query_params.get("limit") or 24), 1), 100)
        return self._envelope(OpsSerializer.order_page(self.get_queryset(), limit=limit))

    def retrieve(self, request, *args, **kwargs):  # type: ignore[override]
        return self._envelope(OpsOverviewService.order_detail(order_no=kwargs[self.lookup_field]))


class OpsPaymentRecordViewSet(OpsReadOnlyViewSet):
    serializer_class = PaymentRecordSerializer
    lookup_field = "payment_reference"

    def get_queryset(self):
        queryset = PaymentRecord.objects.select_related("order").order_by("-updated_at", "-id")
        status = self.request.query_params.get("status") or None
        keyword = (self.request.query_params.get("keyword") or self.request.query_params.get("q") or "").strip()
        if status:
            queryset = queryset.filter(status=status)
        if keyword:
            queryset = queryset.filter(
                Q(payment_reference__icontains=keyword)
                | Q(order__order_no__icontains=keyword)
                | Q(provider_transaction_id__icontains=keyword)
            )
        return queryset


class OpsServiceRecordViewSet(OpsReadOnlyViewSet):
    lookup_field = "service_no"

    def get_queryset(self):
        queryset = ServiceRecord.objects.select_related("order", "target_order", "member").order_by("-created_at", "-id")
        status = self.request.query_params.get("status") or None
        service_type = self.request.query_params.get("service_type") or None
        keyword = (self.request.query_params.get("keyword") or self.request.query_params.get("q") or "").strip()
        if status:
            queryset = queryset.filter(status=status)
        if service_type:
            queryset = queryset.filter(service_type=service_type)
        if keyword:
            queryset = queryset.filter(
                Q(service_no__icontains=keyword)
                | Q(order__order_no__icontains=keyword)
                | Q(target_order__order_no__icontains=keyword)
            )
        return queryset

    def list(self, request, *args, **kwargs):  # type: ignore[override]
        queryset = self.get_queryset()[:60]
        payload = {
            "items": ServiceRecordSerializer(queryset, many=True).data,
            "total": self.get_queryset().count(),
            "filters": {
                "status": request.query_params.get("status") or "",
                "service_type": request.query_params.get("service_type") or "",
                "keyword": request.query_params.get("keyword") or request.query_params.get("q") or "",
            },
        }
        return self._envelope(payload)

    def retrieve(self, request, *args, **kwargs):  # type: ignore[override]
        return self._envelope(OpsOverviewService.service_record_detail(service_no=kwargs[self.lookup_field]))


class OpsAgentSessionViewSet(OpsReadOnlyViewSet):
    serializer_class = AgentSessionSerializer
    lookup_field = "session_id"

    def get_queryset(self):
        queryset = AgentSession.objects.select_related("member").prefetch_related("runs").order_by("-updated_at", "-id")
        status = self.request.query_params.get("status") or None
        keyword = (self.request.query_params.get("keyword") or self.request.query_params.get("q") or "").strip()
        if status:
            queryset = queryset.filter(status=status)
        if keyword:
            queryset = queryset.filter(
                Q(title__icontains=keyword)
                | Q(last_intent__icontains=keyword)
                | Q(last_tool_name__icontains=keyword)
                | Q(member__mobile__icontains=keyword)
            )
        return queryset


class OpsAgentRunViewSet(OpsReadOnlyViewSet):
    serializer_class = AgentRunSerializer
    lookup_field = "run_id"

    def get_queryset(self):
        queryset = AgentRun.objects.select_related("session", "member").order_by("-created_at", "-id")
        status = self.request.query_params.get("status") or None
        planner_mode = self.request.query_params.get("planner_mode") or None
        selected_tool = self.request.query_params.get("selected_tool") or None
        keyword = (self.request.query_params.get("keyword") or self.request.query_params.get("q") or "").strip()
        if status:
            queryset = queryset.filter(status=status)
        if planner_mode:
            queryset = queryset.filter(planner_mode=planner_mode)
        if selected_tool:
            queryset = queryset.filter(selected_tool=selected_tool)
        if keyword:
            queryset = queryset.filter(
                Q(intent__icontains=keyword)
                | Q(selected_tool__icontains=keyword)
                | Q(user_message__icontains=keyword)
                | Q(member__mobile__icontains=keyword)
            )
        return queryset


class OpsSeatAssignmentViewSet(OpsReadOnlyViewSet):
    serializer_class = SeatAssignmentSerializer

    def get_queryset(self):
        queryset = SeatAssignment.objects.select_related(
            "order",
            "order_ticket",
            "order_passenger",
            "seat_layout",
            "flight_instance",
        ).order_by("-assigned_at", "-id")
        status = self.request.query_params.get("status") or None
        keyword = (self.request.query_params.get("keyword") or self.request.query_params.get("q") or "").strip()
        if status:
            queryset = queryset.filter(status=status)
        if keyword:
            queryset = queryset.filter(
                Q(order__order_no__icontains=keyword)
                | Q(order_passenger__name__icontains=keyword)
                | Q(order_ticket__ticket_number__icontains=keyword)
            )
        return queryset[:80]


class OpsCheckinViewSet(OpsReadOnlyViewSet):
    serializer_class = CheckinRecordSerializer
    lookup_field = "boarding_pass_no"

    def get_queryset(self):
        queryset = CheckinRecord.objects.select_related(
            "order",
            "order_ticket",
            "order_passenger",
            "seat_assignment",
            "seat_assignment__seat_layout",
        ).order_by("-checked_in_at", "-id")
        status = self.request.query_params.get("status") or None
        keyword = (self.request.query_params.get("keyword") or self.request.query_params.get("q") or "").strip()
        if status:
            queryset = queryset.filter(status=status)
        if keyword:
            queryset = queryset.filter(
                Q(order__order_no__icontains=keyword)
                | Q(order_passenger__name__icontains=keyword)
                | Q(boarding_pass_no__icontains=keyword)
            )
        return queryset[:80]


class OpsBaggagePurchaseViewSet(OpsReadOnlyViewSet):
    serializer_class = BaggagePurchaseSerializer

    def get_queryset(self):
        queryset = BaggagePurchase.objects.select_related("order", "order_passenger").order_by("-purchased_at", "-id")
        status = self.request.query_params.get("status") or None
        keyword = (self.request.query_params.get("keyword") or self.request.query_params.get("q") or "").strip()
        if status:
            queryset = queryset.filter(status=status)
        if keyword:
            queryset = queryset.filter(
                Q(order__order_no__icontains=keyword)
                | Q(order_passenger__name__icontains=keyword)
            )
        return queryset[:80]
