from __future__ import annotations

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.routers import DefaultRouter

from apps.member.models import Member
from apps.orders.services import OrderQueryService
from apps.servicing.models import FareRuleProfile
from apps.servicing.serializers import (
    ChangeQuoteRequestSerializer,
    ChangeSubmitRequestSerializer,
    FareRuleProfileSerializer,
    RefundQuoteRequestSerializer,
    RefundSubmitRequestSerializer,
)
from apps.servicing.services import ChangeService, RefundService, ServiceQueryService
from core.viewsets import EnvelopeModelViewSet


class FareRuleProfileViewSet(EnvelopeModelViewSet):
    queryset = FareRuleProfile.objects.select_related("route", "route__origin", "route__destination").order_by(
        "-priority", "id"
    )
    serializer_class = FareRuleProfileSerializer
    permission_classes = [AllowAny]
    pagination_class = None


router = DefaultRouter()
router.register(r"fare-rule-profiles", FareRuleProfileViewSet, basename="fare-rule-profile")


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def refund_quote(request: Request, order_no: str):
    member: Member = request.user  # type: ignore[assignment]
    serializer = RefundQuoteRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    order = OrderQueryService.get_for_member(member=member, order_no=order_no)
    payload = RefundService.quote(order=order, passenger_ids=serializer.validated_data.get("passenger_ids"))
    return Response({"success": True, "message": "", "content": payload})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def refund_submit(request: Request, order_no: str):
    member: Member = request.user  # type: ignore[assignment]
    serializer = RefundSubmitRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    payload = RefundService.submit(
        member=member,
        order_no=order_no,
        passenger_ids=serializer.validated_data.get("passenger_ids"),
        idempotency_key=serializer.validated_data.get("idempotency_key"),
    )
    return Response({"success": True, "message": "", "content": payload}, status=201 if payload["created"] else 200)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def change_quote(request: Request, order_no: str):
    member: Member = request.user  # type: ignore[assignment]
    serializer = ChangeQuoteRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    order = OrderQueryService.get_for_member(member=member, order_no=order_no)
    payload = ChangeService.quote(order=order, new_offer_id=serializer.validated_data["new_offer_id"])
    return Response({"success": True, "message": "", "content": payload})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def change_submit(request: Request, order_no: str):
    member: Member = request.user  # type: ignore[assignment]
    serializer = ChangeSubmitRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    payload = ChangeService.submit(
        member=member,
        order_no=order_no,
        new_hold_id=serializer.validated_data["new_hold_id"],
        idempotency_key=serializer.validated_data.get("idempotency_key"),
    )
    return Response({"success": True, "message": "", "content": payload}, status=201 if payload["created"] else 200)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def service_list(request: Request, order_no: str):
    member: Member = request.user  # type: ignore[assignment]
    payload = ServiceQueryService.list_for_order(member=member, order_no=order_no)
    return Response({"success": True, "message": "", "content": payload})
