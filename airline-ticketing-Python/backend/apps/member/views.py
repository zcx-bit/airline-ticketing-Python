from __future__ import annotations

import random

from django.core.cache import cache
from django.db import transaction
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request

from apps.member.models import Member, Passenger
from apps.orders.services import OrderQueryService
from apps.member.serializers import (
    LoginSerializer,
    PassengerRespSerializer,
    PassengerSaveSerializer,
    SendCodeSerializer,
)
from core.api import fail, ok
from core.jwt_utils import create_token


SMS_CODE_TTL_SECONDS = 300
SMS_CODE_PREFIX = "sms_code:"


def _cache_key_for_mobile(mobile: str) -> str:
    return f"{SMS_CODE_PREFIX}{mobile}"


@api_view(["POST"])
@permission_classes([AllowAny])
def send_code(request: Request):
    """Mock SMS code sender.

    The Java demo prints the code in logs; we do similar but keep it deterministic in dev.
    """

    ser = SendCodeSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    mobile = ser.validated_data["mobile"]

    # Dev-friendly: deterministic code so you can log in without a real SMS provider.
    code = "123456"
    cache.set(_cache_key_for_mobile(mobile), code, timeout=SMS_CODE_TTL_SECONDS)

    return ok(None, message="code_sent")


@api_view(["POST"])
@permission_classes([AllowAny])
def login(request: Request):
    """Login with mobile + code.

    On success:
      - create Member if missing
      - issue JWT token (HMAC)
      - return {id, mobile, token}
    """

    ser = LoginSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    mobile = ser.validated_data["mobile"]
    code = ser.validated_data["code"]

    expected = cache.get(_cache_key_for_mobile(mobile))
    if expected is None:
        # For local demos: also accept 123456 even if cache was flushed.
        expected = "123456"

    if str(code) != str(expected):
        return fail("验证码错误或已过期", status_code=400)

    with transaction.atomic():
        member, _created = Member.objects.get_or_create(mobile=mobile)

    token = create_token(member_id=member.id, mobile=member.mobile)
    return ok({"id": member.id, "mobile": member.mobile, "token": token})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def query_mine(request: Request):
    member: Member = request.user  # type: ignore[assignment]
    qs = Passenger.objects.filter(member=member).order_by("-id")
    return ok(PassengerRespSerializer(qs, many=True).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def save_passenger(request: Request):
    member: Member = request.user  # type: ignore[assignment]

    ser = PassengerSaveSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    data = ser.validated_data

    passenger_id = data.get("id")

    with transaction.atomic():
        if passenger_id:
            passenger = Passenger.objects.select_for_update().get(id=passenger_id, member=member)
            for field in ["name", "id_card", "passenger_type"]:
                if field in data:
                    setattr(passenger, field, data[field])
            passenger.save()
        else:
            Passenger.objects.create(
                member=member,
                name=data["name"],
                id_card=data["id_card"],
                passenger_type=data.get("passenger_type", "ADULT"),
            )

    return ok(None)


@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def delete_passenger(request: Request, id: int):
    member: Member = request.user  # type: ignore[assignment]
    Passenger.objects.filter(id=id, member=member).delete()
    return ok(None)



@api_view(["GET"])
@permission_classes([IsAuthenticated])
def profile_summary(request: Request):
    member: Member = request.user  # type: ignore[assignment]
    orders = list(OrderQueryService.base_queryset().filter(member=member)[:5])
    return ok({
        "member": {
            "id": member.id,
            "mobile": member.mobile,
        },
        "passenger_count": Passenger.objects.filter(member=member).count(),
        "recent_orders": [OrderQueryService.serialize_summary(order) for order in orders],
    })
