from __future__ import annotations

import copy
import hashlib
import json
import time
from dataclasses import dataclass
from typing import Any

from django.conf import settings
from django.core.cache import cache
from django.core.paginator import EmptyPage, Paginator
from django.db.models import Count, QuerySet
from django.utils import timezone

from apps.shopping.demand_signals import SearchDemandSignalService
from apps.shopping.serializers import FlightSearchQuerySerializer, FlightSearchResultSerializer
from apps.supply.models import FlightInstance, FlightInstanceStatus, SeatLayout
from core.cache_version import get_cache_version
from core.metrics import observe_business_operation, record_search_metrics


FLIGHT_SEARCH_CACHE_NAMESPACE = "flight_search"

_SORT_FIELDS = {
    FlightSearchQuerySerializer.SORT_DEPARTURE_TIME: [
        "flight__scheduled_departure_time",
        "flight__airline_code",
        "flight__flight_no",
    ],
    FlightSearchQuerySerializer.SORT_ARRIVAL_TIME: [
        "flight__scheduled_arrival_time",
        "flight__airline_code",
        "flight__flight_no",
    ],
    FlightSearchQuerySerializer.SORT_FLIGHT_NO: [
        "flight__airline_code",
        "flight__flight_no",
        "flight__scheduled_departure_time",
    ],
}


@dataclass(frozen=True)
class FlightSearchParams:
    origin: str
    destination: str
    departure_date: Any
    page: int
    page_size: int
    sort: str
    airline_code: str | None = None
    departure_time_from: Any | None = None
    departure_time_to: Any | None = None

    @classmethod
    def from_validated_data(cls, data: dict[str, Any]) -> "FlightSearchParams":
        return cls(
            origin=data["origin"],
            destination=data["destination"],
            departure_date=data["departure_date"],
            page=data.get("page", 1),
            page_size=data.get("page_size", 20),
            sort=data.get("sort", FlightSearchQuerySerializer.SORT_DEPARTURE_TIME),
            airline_code=data.get("airline_code"),
            departure_time_from=data.get("departure_time_from"),
            departure_time_to=data.get("departure_time_to"),
        )

    def normalized(self) -> dict[str, Any]:
        payload = {
            "origin": self.origin,
            "destination": self.destination,
            "departure_date": self.departure_date.isoformat(),
            "page": self.page,
            "page_size": self.page_size,
            "sort": self.sort,
        }
        if self.airline_code:
            payload["airline_code"] = self.airline_code
        if self.departure_time_from:
            payload["departure_time_from"] = self.departure_time_from.isoformat()
        if self.departure_time_to:
            payload["departure_time_to"] = self.departure_time_to.isoformat()
        return payload


class FlightSearchService:
    """Read-optimized flight search with cache-aside caching.

    Milestone 2 additions:
    - Every validated search increments a route-day search heat counter.
    - Quote pricing can later use that counter as a proxy demand signal.
    """

    @classmethod
    def search(cls, params: FlightSearchParams) -> dict[str, Any]:
        with observe_business_operation("flight_search"):
            current_search_heat = SearchDemandSignalService.record_search(
                origin=params.origin,
                destination=params.destination,
                departure_date=params.departure_date,
            )

            version = get_cache_version(FLIGHT_SEARCH_CACHE_NAMESPACE)
            cache_key = cls._build_cache_key(params, version)
            cached = cache.get(cache_key)
            if cached is not None:
                payload = cls._mark_cache_hit(cached, hit=True, current_search_heat=current_search_heat)
                record_search_metrics(cache_hit=True, result_count=len(payload.get("items") or []))
                return payload

            lock_key = f"{cache_key}:lock"
            lock_acquired = cache.add(lock_key, "1", timeout=settings.FLIGHT_SEARCH_CACHE_LOCK_SECONDS)

            if lock_acquired:
                try:
                    payload = cls._query_and_serialize(params, version=version, current_search_heat=current_search_heat)
                    cache.set(cache_key, payload, timeout=settings.FLIGHT_SEARCH_CACHE_TTL_SECONDS)
                    marked = cls._mark_cache_hit(payload, hit=False, current_search_heat=current_search_heat)
                    record_search_metrics(cache_hit=False, result_count=len(marked.get("items") or []))
                    return marked
                finally:
                    cache.delete(lock_key)

            wait_seconds = settings.FLIGHT_SEARCH_CACHE_POLL_INTERVAL_MS / 1000
            for _ in range(settings.FLIGHT_SEARCH_CACHE_POLL_RETRIES):
                time.sleep(wait_seconds)
                cached = cache.get(cache_key)
                if cached is not None:
                    payload = cls._mark_cache_hit(cached, hit=True, current_search_heat=current_search_heat)
                    record_search_metrics(cache_hit=True, result_count=len(payload.get("items") or []))
                    return payload

            payload = cls._query_and_serialize(params, version=version, current_search_heat=current_search_heat)
            cache.set(cache_key, payload, timeout=settings.FLIGHT_SEARCH_CACHE_TTL_SECONDS)
            marked = cls._mark_cache_hit(payload, hit=False, current_search_heat=current_search_heat)
            record_search_metrics(cache_hit=False, result_count=len(marked.get("items") or []))
            return marked

    @classmethod
    def _query_and_serialize(
        cls,
        params: FlightSearchParams,
        *,
        version: int,
        current_search_heat: int,
    ) -> dict[str, Any]:
        queryset = cls._base_queryset(params)
        paginator = Paginator(queryset, params.page_size)

        try:
            page_obj = paginator.page(params.page)
        except EmptyPage:
            page_obj = paginator.page(paginator.num_pages) if paginator.count else []

        if page_obj:
            objects = list(page_obj.object_list)
        else:
            objects = []

        seat_count_by_aircraft = cls._seat_count_map(objects)
        items = FlightSearchResultSerializer(
            objects,
            many=True,
            context={"seat_count_by_aircraft": seat_count_by_aircraft},
        ).data

        current_page = page_obj.number if page_obj else params.page
        num_pages = paginator.num_pages if paginator.count else 0

        return {
            "items": items,
            "meta": {
                "query": params.normalized(),
                "pagination": {
                    "page": current_page,
                    "page_size": params.page_size,
                    "total": paginator.count,
                    "num_pages": num_pages,
                    "has_next": page_obj.has_next() if page_obj else False,
                    "has_previous": page_obj.has_previous() if page_obj else False,
                },
                "cache": {
                    "hit": False,
                    "ttl_seconds": settings.FLIGHT_SEARCH_CACHE_TTL_SECONDS,
                    "version": version,
                    "namespace": FLIGHT_SEARCH_CACHE_NAMESPACE,
                },
                "demand_signals": {
                    "route_day_searches": current_search_heat,
                    "ttl_seconds": settings.SEARCH_HEAT_TTL_SECONDS,
                    "source": "cache_search_activity",
                },
                "generated_at": timezone.now().isoformat(),
            },
        }

    @staticmethod
    def _seat_count_map(objects: list[FlightInstance]) -> dict[int, int]:
        aircraft_ids = {obj.flight.aircraft_id for obj in objects if obj.flight and obj.flight.aircraft_id}
        if not aircraft_ids:
            return {}

        rows = (
            SeatLayout.objects.filter(aircraft_id__in=aircraft_ids)
            .values("aircraft_id")
            .annotate(total=Count("id"))
        )
        return {row["aircraft_id"]: row["total"] for row in rows}

    @staticmethod
    def _base_queryset(params: FlightSearchParams) -> QuerySet[FlightInstance]:
        queryset = (
            FlightInstance.objects.select_related(
                "flight",
                "flight__route",
                "flight__route__origin",
                "flight__route__destination",
                "flight__aircraft",
            )
            .filter(
                departure_date=params.departure_date,
                status=FlightInstanceStatus.SCHEDULED,
                flight__active=True,
                flight__route__active=True,
                flight__route__origin__iata_code=params.origin,
                flight__route__destination__iata_code=params.destination,
            )
        )

        if params.airline_code:
            queryset = queryset.filter(flight__airline_code=params.airline_code)
        if params.departure_time_from:
            queryset = queryset.filter(flight__scheduled_departure_time__gte=params.departure_time_from)
        if params.departure_time_to:
            queryset = queryset.filter(flight__scheduled_departure_time__lte=params.departure_time_to)

        order_fields = _SORT_FIELDS.get(
            params.sort,
            _SORT_FIELDS[FlightSearchQuerySerializer.SORT_DEPARTURE_TIME],
        )
        return queryset.order_by(*order_fields)

    @staticmethod
    def _mark_cache_hit(payload: dict[str, Any], *, hit: bool, current_search_heat: int) -> dict[str, Any]:
        clone = copy.deepcopy(payload)
        clone.setdefault("meta", {}).setdefault("cache", {})["hit"] = hit
        clone.setdefault("meta", {}).setdefault("demand_signals", {}).update(
            {
                "route_day_searches": current_search_heat,
                "ttl_seconds": settings.SEARCH_HEAT_TTL_SECONDS,
                "source": "cache_search_activity",
            }
        )
        return clone

    @staticmethod
    def _build_cache_key(params: FlightSearchParams, version: int) -> str:
        normalized = json.dumps(params.normalized(), sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        return f"{FLIGHT_SEARCH_CACHE_NAMESPACE}:v{version}:{digest}"
