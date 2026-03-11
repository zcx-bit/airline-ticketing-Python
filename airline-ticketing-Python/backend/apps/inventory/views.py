from __future__ import annotations

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.inventory.serializers import CreateHoldRequestSerializer, ReleaseHoldRequestSerializer
from apps.inventory.services import InventoryHoldService
from apps.offers.services import OfferQuoteService


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_hold(request: Request):
    serializer = CreateHoldRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    offer_payload = OfferQuoteService.get_offer(serializer.validated_data["offer_id"])
    payload = InventoryHoldService.create_from_offer_payload(offer_payload, member=request.user)
    return Response({"success": True, "message": "", "content": payload}, status=201)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_hold(request: Request, hold_id: str):
    payload = InventoryHoldService.get_hold(hold_id)
    return Response({"success": True, "message": "", "content": payload})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def release_hold(request: Request, hold_id: str):
    serializer = ReleaseHoldRequestSerializer(data=request.data or {})
    serializer.is_valid(raise_exception=True)
    payload = InventoryHoldService.release_hold(hold_id)
    return Response({"success": True, "message": "", "content": payload})
