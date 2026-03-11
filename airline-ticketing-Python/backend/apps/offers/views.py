from __future__ import annotations

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.request import Request

from apps.offers.serializers import OfferQuoteRequestSerializer
from apps.offers.services import OfferQuoteService
from core.api import ok


@api_view(["POST"])
@permission_classes([AllowAny])
def quote_offer(request: Request):
    serializer = OfferQuoteRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    payload = OfferQuoteService.quote(serializer.validated_data)
    return ok(payload)


@api_view(["GET"])
@permission_classes([AllowAny])
def get_offer(request: Request, offer_id: str):
    payload = OfferQuoteService.get_offer(offer_id)
    return ok(payload)
