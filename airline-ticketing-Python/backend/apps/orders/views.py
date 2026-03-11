from __future__ import annotations

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.member.models import Member
from apps.orders.serializers import (
    CreateOrderRequestSerializer,
    PaymentIntentRequestSerializer,
    PaymentWebhookRequestSerializer,
)
from apps.orders.services import (
    OrderCreationService,
    OrderQueryService,
    PaymentIntentService,
    PaymentWebhookService,
)


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def orders_collection(request: Request):
    member: Member = request.user  # type: ignore[assignment]

    if request.method == "GET":
        orders = OrderQueryService.base_queryset().filter(member=member)
        payload = [OrderQueryService.serialize(order) for order in orders[:50]]
        return Response({"success": True, "message": "", "content": payload})

    serializer = CreateOrderRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    result = OrderCreationService.create_order(member=member, payload=serializer.validated_data)
    status_code = 201 if result["created"] else 200
    return Response({"success": True, "message": "", "content": result}, status=status_code)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def order_detail(request: Request, order_no: str):
    member: Member = request.user  # type: ignore[assignment]
    order = OrderQueryService.get_for_member(member=member, order_no=order_no)
    return Response({"success": True, "message": "", "content": OrderQueryService.serialize(order)})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def order_summary(request: Request, order_no: str):
    member: Member = request.user  # type: ignore[assignment]
    order = OrderQueryService.get_for_member(member=member, order_no=order_no)
    return Response({"success": True, "message": "", "content": OrderQueryService.serialize_summary(order)})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_payment_intent(request: Request):
    member: Member = request.user  # type: ignore[assignment]
    serializer = PaymentIntentRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    payload = PaymentIntentService.create_intent(
        member=member,
        order_no=serializer.validated_data["order_no"],
        provider=serializer.validated_data.get("provider", "MOCK_PAY"),
    )
    return Response({"success": True, "message": "", "content": payload}, status=201)


@api_view(["POST"])
@permission_classes([AllowAny])
def payment_webhook(request: Request):
    serializer = PaymentWebhookRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    payload = PaymentWebhookService.handle_webhook(serializer.validated_data)
    return Response({"success": True, "message": "", "content": payload})
