from __future__ import annotations

from datetime import date
from typing import Any

from django.conf import settings
from django.core.cache import cache


class SearchDemandSignalService:
    """Tiny cache-backed demand signal storage.

    Milestone 2 does not have real bookings yet, so we use recent shopping activity
    as a light-weight proxy for demand pressure.
    """

    NAMESPACE = "search_heat"

    @classmethod
    def build_route_day_key(cls, *, origin: str, destination: str, departure_date: date) -> str:
        return f"{cls.NAMESPACE}:{origin}:{destination}:{departure_date.isoformat()}"

    @classmethod
    def record_search(cls, *, origin: str, destination: str, departure_date: date) -> int:
        key = cls.build_route_day_key(
            origin=origin,
            destination=destination,
            departure_date=departure_date,
        )
        cache.add(key, 0, timeout=settings.SEARCH_HEAT_TTL_SECONDS)
        try:
            return int(cache.incr(key))
        except (ValueError, NotImplementedError):
            value = int(cache.get(key, 0) or 0) + 1
            cache.set(key, value, timeout=settings.SEARCH_HEAT_TTL_SECONDS)
            return value

    @classmethod
    def get_heat(cls, *, origin: str, destination: str, departure_date: date) -> int:
        key = cls.build_route_day_key(
            origin=origin,
            destination=destination,
            departure_date=departure_date,
        )
        try:
            return int(cache.get(key, 0) or 0)
        except (TypeError, ValueError):
            return 0

    @classmethod
    def snapshot(cls, *, origin: str, destination: str, departure_date: date) -> dict[str, Any]:
        heat = cls.get_heat(origin=origin, destination=destination, departure_date=departure_date)
        return {
            "route_day_searches": heat,
            "ttl_seconds": settings.SEARCH_HEAT_TTL_SECONDS,
            "source": "cache_search_activity",
        }
