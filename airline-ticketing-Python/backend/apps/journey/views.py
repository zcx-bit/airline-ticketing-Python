from __future__ import annotations

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.journey.serializers import (
    BaggagePurchaseRequestSerializer,
    BaggageQuoteRequestSerializer,
    CheckinEligibilityRequestSerializer,
    CheckinSubmitRequestSerializer,
    SeatReleaseRequestSerializer,
    SeatSelectionRequestSerializer,
)
from apps.journey.services import (
    JourneyBaggageService,
    JourneyCheckinService,
    JourneyQueryService,
    JourneySeatService,
)
from apps.member.models import Member


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def journey_overview(request: Request, order_no: str):
    member: Member = request.user  # type: ignore[assignment]
    payload = JourneyQueryService.overview_for_member(member=member, order_no=order_no)
    return Response({"success": True, "message": "", "content": payload})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def seat_map(request: Request, order_no: str):
    member: Member = request.user  # type: ignore[assignment]
    payload = JourneySeatService.seat_map_for_member(member=member, order_no=order_no)
    return Response({"success": True, "message": "", "content": payload})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def seat_select(request: Request, order_no: str):
    member: Member = request.user  # type: ignore[assignment]
    serializer = SeatSelectionRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    payload = JourneySeatService.select_seat(
        member=member,
        order_no=order_no,
        order_passenger_id=serializer.validated_data["order_passenger_id"],
        seat_layout_id=serializer.validated_data["seat_layout_id"],
    )
    return Response({"success": True, "message": "", "content": payload}, status=201 if payload.get("created") else 200)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def seat_release(request: Request, order_no: str):
    member: Member = request.user  # type: ignore[assignment]
    serializer = SeatReleaseRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    payload = JourneySeatService.release_selected_seat(
        member=member,
        order_no=order_no,
        order_passenger_id=serializer.validated_data["order_passenger_id"],
        reason=serializer.validated_data.get("reason") or "",
    )
    return Response({"success": True, "message": "", "content": payload})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def baggage_quote(request: Request, order_no: str):
    member: Member = request.user  # type: ignore[assignment]
    serializer = BaggageQuoteRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    payload = JourneyBaggageService.quote_for_member(
        member=member,
        order_no=order_no,
        order_passenger_id=serializer.validated_data["order_passenger_id"],
        pieces=serializer.validated_data["pieces"],
        total_weight_kg=serializer.validated_data["total_weight_kg"],
    )
    return Response({"success": True, "message": "", "content": payload})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def baggage_purchase(request: Request, order_no: str):
    member: Member = request.user  # type: ignore[assignment]
    serializer = BaggagePurchaseRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    payload = JourneyBaggageService.purchase_for_member(
        member=member,
        order_no=order_no,
        order_passenger_id=serializer.validated_data["order_passenger_id"],
        pieces=serializer.validated_data["pieces"],
        total_weight_kg=serializer.validated_data["total_weight_kg"],
        note=serializer.validated_data.get("note") or "",
    )
    return Response({"success": True, "message": "", "content": payload}, status=201)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def checkin_eligibility(request: Request, order_no: str):
    member: Member = request.user  # type: ignore[assignment]
    serializer = CheckinEligibilityRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    payload = JourneyCheckinService.eligibility_for_member(
        member=member,
        order_no=order_no,
        order_passenger_ids=serializer.validated_data.get("order_passenger_ids") or None,
    )
    return Response({"success": True, "message": "", "content": payload})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def checkin_submit(request: Request, order_no: str):
    member: Member = request.user  # type: ignore[assignment]
    serializer = CheckinSubmitRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    payload = JourneyCheckinService.submit_for_member(
        member=member,
        order_no=order_no,
        order_passenger_ids=serializer.validated_data.get("order_passenger_ids") or None,
        channel=serializer.validated_data.get("channel") or "ONLINE",
    )
    return Response({"success": True, "message": "", "content": payload}, status=201 if payload.get("created_count") else 200)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def boarding_pass_list(request: Request, order_no: str):
    member: Member = request.user  # type: ignore[assignment]
    payload = JourneyCheckinService.list_boarding_passes_for_member(member=member, order_no=order_no)
    return Response({"success": True, "message": "", "content": payload})
