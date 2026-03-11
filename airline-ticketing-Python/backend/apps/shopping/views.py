from __future__ import annotations

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.request import Request

from apps.shopping.serializers import FlightSearchQuerySerializer
from apps.shopping.services import FlightSearchParams, FlightSearchService
from apps.supply.models import Airport, FlightInstance, Route
from core.api import ok


@api_view(["GET"])
@permission_classes([AllowAny])
def search_flights(request: Request):
    serializer = FlightSearchQuerySerializer(data=request.query_params)
    serializer.is_valid(raise_exception=True)

    params = FlightSearchParams.from_validated_data(serializer.validated_data)
    payload = FlightSearchService.search(params)
    return ok(payload)


@api_view(["GET"])
@permission_classes([AllowAny])
def landing(request: Request):
    airports = list(Airport.objects.order_by("iata_code")[:24])
    routes = list(
        Route.objects.select_related("origin", "destination")
        .filter(active=True)
        .order_by("-updated_at", "id")[:8]
    )
    features = [
        {"title": "动态报价", "description": "报价会读取时间、库存与搜索热度，实时生成 Offer。"},
        {"title": "库存锁定", "description": "支付前先 Hold，避免高并发下的超卖。"},
        {"title": "出行服务", "description": "支持值机、选座、托运与登机牌查看。"},
        {"title": "智能助手", "description": "可通过 Agent 统一调用 Search / Offer / Journey 工具。"},
    ]
    return ok({
        "airports": [
            {
                "iata_code": airport.iata_code,
                "name": airport.name,
                "city": airport.city,
                "country": airport.country,
            }
            for airport in airports
        ],
        "popular_routes": [
            {
                "route_id": route.id,
                "origin": {
                    "iata_code": route.origin.iata_code,
                    "city": route.origin.city,
                    "name": route.origin.name,
                },
                "destination": {
                    "iata_code": route.destination.iata_code,
                    "city": route.destination.city,
                    "name": route.destination.name,
                },
                "distance_km": route.distance_km,
                "market_multiplier": str(route.market_multiplier),
            }
            for route in routes
        ],
        "features": features,
        "stats": {
            "airport_count": Airport.objects.count(),
            "route_count": Route.objects.filter(active=True).count(),
            "flight_instance_count": FlightInstance.objects.count(),
        },
        "default_search": {
            "adult_count": 1,
            "child_count": 0,
            "infant_count": 0,
            "cabin_class": "ECONOMY",
            "include_seat_selection": False,
            "checked_baggage_pieces": 0,
        },
    })
