from __future__ import annotations

import json
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import uuid4

from django.conf import settings
from django.core.cache import cache
from django.db.models import Count
from django.utils import timezone
from redis import Redis
from redis.exceptions import RedisError
from rest_framework.exceptions import NotFound, ValidationError

from apps.supply.models import FlightInstance, FlightInstanceStatus, SeatLayout
from core.metrics import observe_business_operation, record_business_event, record_hold_operation


HOLD_STATUS_HELD = "HELD"
HOLD_STATUS_RELEASED = "RELEASED"
HOLD_CONSUMED_TTL_SECONDS = 7 * 24 * 3600

_LOCAL_LOCK = threading.RLock()

_CREATE_HOLD_LUA = """
local confirmed_key = KEYS[1]
local held_key = KEYS[2]
local index_key = KEYS[3]
local qty_key = KEYS[4]
local detail_key = KEYS[5]

local now_ts = tonumber(ARGV[1])
local ttl_seconds = tonumber(ARGV[2])
local hold_id = ARGV[3]
local requested_qty = tonumber(ARGV[4])
local capacity = tonumber(ARGV[5])
local detail_json = ARGV[6]

local expired_ids = redis.call('ZRANGEBYSCORE', index_key, '-inf', now_ts)
if #expired_ids > 0 then
  local reclaimed = 0
  for _, expired_hold_id in ipairs(expired_ids) do
    local qty = tonumber(redis.call('HGET', qty_key, expired_hold_id) or '0')
    if qty > 0 then
      reclaimed = reclaimed + qty
    end
    redis.call('HDEL', qty_key, expired_hold_id)
    redis.call('ZREM', index_key, expired_hold_id)
  end

  if reclaimed > 0 then
    local current_held = tonumber(redis.call('GET', held_key) or '0')
    current_held = current_held - reclaimed
    if current_held <= 0 then
      redis.call('DEL', held_key)
    else
      redis.call('SET', held_key, current_held)
    end
  end
end

local confirmed = tonumber(redis.call('GET', confirmed_key) or '0')
local held = tonumber(redis.call('GET', held_key) or '0')
local available_before = capacity - confirmed - held
if available_before < requested_qty then
  return {0, available_before, confirmed, held, 0}
end

local expire_at = now_ts + ttl_seconds
redis.call('INCRBY', held_key, requested_qty)
redis.call('HSET', qty_key, hold_id, requested_qty)
redis.call('ZADD', index_key, expire_at, hold_id)
redis.call('SET', detail_key, detail_json, 'EX', ttl_seconds)

local held_after = tonumber(redis.call('GET', held_key) or '0')
local available_after = capacity - confirmed - held_after
return {1, available_after, confirmed, held_after, expire_at}
"""

_RELEASE_HOLD_LUA = """
local held_key = KEYS[1]
local index_key = KEYS[2]
local qty_key = KEYS[3]
local detail_key = KEYS[4]

local hold_id = ARGV[1]
local qty = tonumber(redis.call('HGET', qty_key, hold_id) or '0')
if qty <= 0 then
  redis.call('DEL', detail_key)
  return {0, tonumber(redis.call('GET', held_key) or '0')}
end

local held_after = tonumber(redis.call('GET', held_key) or '0') - qty
if held_after <= 0 then
  redis.call('DEL', held_key)
  held_after = 0
else
  redis.call('SET', held_key, held_after)
end

redis.call('HDEL', qty_key, hold_id)
redis.call('ZREM', index_key, hold_id)
redis.call('DEL', detail_key)
return {qty, held_after}
"""

_CONFIRM_HOLD_LUA = """
local confirmed_key = KEYS[1]
local held_key = KEYS[2]
local index_key = KEYS[3]
local qty_key = KEYS[4]
local detail_key = KEYS[5]
local consumed_key = KEYS[6]

local hold_id = ARGV[1]
local now_ts = tonumber(ARGV[2])
local consumed_ttl = tonumber(ARGV[3])

local already_confirmed_qty = tonumber(redis.call('GET', consumed_key) or '0')
if already_confirmed_qty > 0 then
  local confirmed = tonumber(redis.call('GET', confirmed_key) or '0')
  local held = tonumber(redis.call('GET', held_key) or '0')
  return {2, already_confirmed_qty, confirmed, held}
end

local expired_ids = redis.call('ZRANGEBYSCORE', index_key, '-inf', now_ts)
if #expired_ids > 0 then
  local reclaimed = 0
  for _, expired_hold_id in ipairs(expired_ids) do
    local qty = tonumber(redis.call('HGET', qty_key, expired_hold_id) or '0')
    if qty > 0 then
      reclaimed = reclaimed + qty
    end
    redis.call('HDEL', qty_key, expired_hold_id)
    redis.call('ZREM', index_key, expired_hold_id)
    if expired_hold_id == hold_id then
      redis.call('DEL', detail_key)
    end
  end

  if reclaimed > 0 then
    local current_held = tonumber(redis.call('GET', held_key) or '0')
    current_held = current_held - reclaimed
    if current_held <= 0 then
      redis.call('DEL', held_key)
    else
      redis.call('SET', held_key, current_held)
    end
  end
end

local qty = tonumber(redis.call('HGET', qty_key, hold_id) or '0')
if qty <= 0 then
  return {0, 0, tonumber(redis.call('GET', confirmed_key) or '0'), tonumber(redis.call('GET', held_key) or '0')}
end

local held_after = tonumber(redis.call('GET', held_key) or '0') - qty
if held_after <= 0 then
  redis.call('DEL', held_key)
  held_after = 0
else
  redis.call('SET', held_key, held_after)
end

local confirmed_after = tonumber(redis.call('GET', confirmed_key) or '0') + qty
redis.call('SET', confirmed_key, confirmed_after)
redis.call('HDEL', qty_key, hold_id)
redis.call('ZREM', index_key, hold_id)
redis.call('DEL', detail_key)
redis.call('SET', consumed_key, qty, 'EX', consumed_ttl)
return {1, qty, confirmed_after, held_after}
"""

_RELEASE_CONFIRMED_LUA = """
local confirmed_key = KEYS[1]
local quantity = tonumber(ARGV[1])

local current_confirmed = tonumber(redis.call('GET', confirmed_key) or '0')
if quantity <= 0 then
  return {1, current_confirmed}
end
if current_confirmed < quantity then
  return {0, current_confirmed}
end

local after = current_confirmed - quantity
if after <= 0 then
  redis.call('DEL', confirmed_key)
  after = 0
else
  redis.call('SET', confirmed_key, after)
end
return {1, after}
"""

_CLEANUP_AND_SNAPSHOT_LUA = """
local confirmed_key = KEYS[1]
local held_key = KEYS[2]
local index_key = KEYS[3]
local qty_key = KEYS[4]

local now_ts = tonumber(ARGV[1])
local expired_ids = redis.call('ZRANGEBYSCORE', index_key, '-inf', now_ts)
if #expired_ids > 0 then
  local reclaimed = 0
  for _, expired_hold_id in ipairs(expired_ids) do
    local qty = tonumber(redis.call('HGET', qty_key, expired_hold_id) or '0')
    if qty > 0 then
      reclaimed = reclaimed + qty
    end
    redis.call('HDEL', qty_key, expired_hold_id)
    redis.call('ZREM', index_key, expired_hold_id)
  end

  if reclaimed > 0 then
    local current_held = tonumber(redis.call('GET', held_key) or '0')
    current_held = current_held - reclaimed
    if current_held <= 0 then
      redis.call('DEL', held_key)
    else
      redis.call('SET', held_key, current_held)
    end
  end
end

local confirmed = tonumber(redis.call('GET', confirmed_key) or '0')
local held = tonumber(redis.call('GET', held_key) or '0')
return {confirmed, held}
"""


@dataclass(frozen=True)
class InventorySnapshot:
    flight_instance_id: int
    cabin_class: str
    cabin_capacity: int
    confirmed_count: int
    held_count: int
    available: int
    source: str
    is_real_time: bool
    consistency: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "flight_instance_id": self.flight_instance_id,
            "cabin_class": self.cabin_class,
            "cabin_capacity": self.cabin_capacity,
            "confirmed_count": self.confirmed_count,
            "held_count": self.held_count,
            "available": self.available,
            "source": self.source,
            "is_real_time": self.is_real_time,
            "consistency": self.consistency,
        }


class CabinCapacityService:
    """Read seat-layout capacity per cabin for a concrete flight instance."""

    @staticmethod
    def capacity_for_instance(flight_instance: FlightInstance, cabin_class: str) -> tuple[int, int]:
        rows = (
            SeatLayout.objects.filter(aircraft_id=flight_instance.flight.aircraft_id)
            .values("cabin_class")
            .annotate(total=Count("id"))
        )
        by_cabin = {row["cabin_class"]: row["total"] for row in rows}
        aircraft_capacity = sum(by_cabin.values()) or int(flight_instance.flight.aircraft.seat_capacity or 0)
        cabin_capacity = int(by_cabin.get(cabin_class, 0) or 0)
        if cabin_capacity <= 0:
            raise ValidationError(f"requested cabin {cabin_class} is not configured on this aircraft")
        return cabin_capacity, aircraft_capacity


class InventoryBackend:
    distributed = False
    source = "best_effort_local"
    consistency = "single_process_lock"

    def inventory_snapshot(self, *, flight_instance_id: int, cabin_class: str, cabin_capacity: int) -> InventorySnapshot:
        raise NotImplementedError

    def create_hold(
        self,
        *,
        hold_id: str,
        flight_instance_id: int,
        cabin_class: str,
        quantity: int,
        cabin_capacity: int,
        ttl_seconds: int,
        detail_payload: dict[str, Any],
    ) -> dict[str, Any]:
        raise NotImplementedError

    def get_hold(self, hold_id: str) -> dict[str, Any] | None:
        raise NotImplementedError

    def release_hold(self, hold_id: str) -> dict[str, Any] | None:
        raise NotImplementedError

    def confirm_hold(self, hold_id: str) -> dict[str, Any] | None:
        raise NotImplementedError

    def release_confirmed(self, *, flight_instance_id: int, cabin_class: str, quantity: int) -> dict[str, Any]:
        raise NotImplementedError


class LocalCacheInventoryBackend(InventoryBackend):
    """Fallback backend for local development and CI.

    It keeps hold state in Django's cache and protects mutations with a process-local
    lock. This is *not* safe across multiple workers, but it keeps the project runnable
    without Redis while still exercising the end-to-end hold flow.
    """

    distributed = False
    source = "local_cache_hold"
    consistency = "best_effort_single_process"

    def inventory_snapshot(self, *, flight_instance_id: int, cabin_class: str, cabin_capacity: int) -> InventorySnapshot:
        with _LOCAL_LOCK:
            bucket = self._cleanup_bucket(flight_instance_id, cabin_class)
            held_count = sum(int(item["quantity"]) for item in bucket.values())
            confirmed_count = int(cache.get(self._confirmed_key(flight_instance_id, cabin_class)) or 0)
            available = max(cabin_capacity - confirmed_count - held_count, 0)
            return InventorySnapshot(
                flight_instance_id=flight_instance_id,
                cabin_class=cabin_class,
                cabin_capacity=cabin_capacity,
                confirmed_count=confirmed_count,
                held_count=held_count,
                available=available,
                source=self.source,
                is_real_time=True,
                consistency=self.consistency,
            )

    def create_hold(
        self,
        *,
        hold_id: str,
        flight_instance_id: int,
        cabin_class: str,
        quantity: int,
        cabin_capacity: int,
        ttl_seconds: int,
        detail_payload: dict[str, Any],
    ) -> dict[str, Any]:
        with _LOCAL_LOCK:
            bucket = self._cleanup_bucket(flight_instance_id, cabin_class)
            confirmed_count = int(cache.get(self._confirmed_key(flight_instance_id, cabin_class)) or 0)
            held_count = sum(int(item["quantity"]) for item in bucket.values())
            available_before = cabin_capacity - confirmed_count - held_count
            if available_before < quantity:
                return {
                    "created": False,
                    "available": max(available_before, 0),
                    "confirmed_count": confirmed_count,
                    "held_count": held_count,
                    "expires_at_epoch": None,
                }

            expires_at = timezone.now() + timedelta(seconds=ttl_seconds)
            bucket[hold_id] = {
                "quantity": int(quantity),
                "expires_at": expires_at.timestamp(),
            }
            cache.set(self._inventory_key(flight_instance_id, cabin_class), bucket, timeout=None)
            cache.set(self._lookup_key(hold_id), {
                "flight_instance_id": flight_instance_id,
                "cabin_class": cabin_class,
            }, timeout=ttl_seconds)
            cache.set(self._detail_key(hold_id), detail_payload, timeout=ttl_seconds)

            held_after = held_count + quantity
            available_after = max(cabin_capacity - confirmed_count - held_after, 0)
            return {
                "created": True,
                "available": available_after,
                "confirmed_count": confirmed_count,
                "held_count": held_after,
                "expires_at_epoch": int(expires_at.timestamp()),
            }

    def get_hold(self, hold_id: str) -> dict[str, Any] | None:
        payload = cache.get(self._detail_key(hold_id))
        if payload is None:
            return None
        clone = dict(payload)
        remaining = self._remaining_seconds(clone.get("expires_at"))
        if remaining <= 0:
            self.release_hold(hold_id)
            return None
        clone["remaining_seconds"] = remaining
        return clone

    def release_hold(self, hold_id: str) -> dict[str, Any] | None:
        with _LOCAL_LOCK:
            detail = cache.get(self._detail_key(hold_id))
            lookup = cache.get(self._lookup_key(hold_id))
            if lookup is None:
                if detail is not None:
                    cache.delete(self._detail_key(hold_id))
                return None

            flight_instance_id = int(lookup["flight_instance_id"])
            cabin_class = lookup["cabin_class"]
            bucket = self._cleanup_bucket(flight_instance_id, cabin_class)
            hold_meta = bucket.pop(hold_id, None)
            cache.set(self._inventory_key(flight_instance_id, cabin_class), bucket, timeout=None)
            cache.delete(self._lookup_key(hold_id))
            cache.delete(self._detail_key(hold_id))

            if hold_meta is None:
                return None
            return {
                "hold_id": hold_id,
                "released_quantity": int(hold_meta["quantity"]),
            }

    def confirm_hold(self, hold_id: str) -> dict[str, Any] | None:
        with _LOCAL_LOCK:
            consumed = cache.get(self._consumed_key(hold_id))
            if consumed is not None:
                return {
                    "hold_id": hold_id,
                    "confirmed": False,
                    "already_confirmed": True,
                    "confirmed_quantity": int(consumed.get("confirmed_quantity") or 0),
                }

            lookup = cache.get(self._lookup_key(hold_id))
            detail = cache.get(self._detail_key(hold_id))
            if lookup is None or detail is None:
                return None

            flight_instance_id = int(lookup["flight_instance_id"])
            cabin_class = lookup["cabin_class"]
            bucket = self._cleanup_bucket(flight_instance_id, cabin_class)
            hold_meta = bucket.pop(hold_id, None)
            if hold_meta is None:
                cache.delete(self._lookup_key(hold_id))
                cache.delete(self._detail_key(hold_id))
                return None

            confirmed_key = self._confirmed_key(flight_instance_id, cabin_class)
            confirmed_before = int(cache.get(confirmed_key) or 0)
            quantity = int(hold_meta["quantity"])
            confirmed_after = confirmed_before + quantity
            cache.set(confirmed_key, confirmed_after, timeout=None)
            cache.set(self._inventory_key(flight_instance_id, cabin_class), bucket, timeout=None)
            cache.delete(self._lookup_key(hold_id))
            cache.delete(self._detail_key(hold_id))
            cache.set(
                self._consumed_key(hold_id),
                {
                    "confirmed_quantity": quantity,
                    "confirmed_at": timezone.now().isoformat(),
                },
                timeout=HOLD_CONSUMED_TTL_SECONDS,
            )
            return {
                "hold_id": hold_id,
                "confirmed": True,
                "already_confirmed": False,
                "confirmed_quantity": quantity,
                "confirmed_count": confirmed_after,
            }

    def release_confirmed(self, *, flight_instance_id: int, cabin_class: str, quantity: int) -> dict[str, Any]:
        with _LOCAL_LOCK:
            confirmed_key = self._confirmed_key(flight_instance_id, cabin_class)
            confirmed_before = int(cache.get(confirmed_key) or 0)
            if quantity <= 0:
                return {
                    "released_quantity": 0,
                    "confirmed_before": confirmed_before,
                    "confirmed_after": confirmed_before,
                }
            if confirmed_before < quantity:
                raise ValidationError("confirmed inventory is lower than requested release quantity")
            confirmed_after = confirmed_before - int(quantity)
            if confirmed_after <= 0:
                cache.delete(confirmed_key)
                confirmed_after = 0
            else:
                cache.set(confirmed_key, confirmed_after, timeout=None)
            return {
                "released_quantity": int(quantity),
                "confirmed_before": confirmed_before,
                "confirmed_after": confirmed_after,
            }

    def _cleanup_bucket(self, flight_instance_id: int, cabin_class: str) -> dict[str, dict[str, Any]]:
        inventory_key = self._inventory_key(flight_instance_id, cabin_class)
        bucket = cache.get(inventory_key) or {}
        now_ts = timezone.now().timestamp()
        dirty = False
        for hold_id, item in list(bucket.items()):
            if float(item.get("expires_at") or 0) <= now_ts:
                bucket.pop(hold_id, None)
                cache.delete(self._lookup_key(hold_id))
                cache.delete(self._detail_key(hold_id))
                dirty = True
        if dirty:
            cache.set(inventory_key, bucket, timeout=None)
        return bucket

    @staticmethod
    def _remaining_seconds(expires_at_raw: Any) -> int:
        if not expires_at_raw:
            return 0
        if isinstance(expires_at_raw, str):
            expires_at = datetime.fromisoformat(expires_at_raw)
        elif isinstance(expires_at_raw, datetime):
            expires_at = expires_at_raw
        else:
            return 0
        if timezone.is_naive(expires_at):
            expires_at = timezone.make_aware(expires_at, timezone.get_current_timezone())
        return max(0, int((expires_at - timezone.now()).total_seconds()))

    @staticmethod
    def _inventory_key(flight_instance_id: int, cabin_class: str) -> str:
        return f"inventory:local:bucket:{flight_instance_id}:{cabin_class}"

    @staticmethod
    def _lookup_key(hold_id: str) -> str:
        return f"inventory:local:lookup:{hold_id}"

    @staticmethod
    def _detail_key(hold_id: str) -> str:
        return f"inventory:hold:detail:{hold_id}"

    @staticmethod
    def _consumed_key(hold_id: str) -> str:
        return f"inventory:hold:consumed:{hold_id}"

    @staticmethod
    def _confirmed_key(flight_instance_id: int, cabin_class: str) -> str:
        return f"inventory:confirmed:{flight_instance_id}:{cabin_class}"


class RedisInventoryBackend(InventoryBackend):
    distributed = True
    source = "redis_atomic_hold"
    consistency = "redis_lua_atomic"

    def __init__(self, client: Redis):
        self.client = client
        self._create_script = self.client.register_script(_CREATE_HOLD_LUA)
        self._release_script = self.client.register_script(_RELEASE_HOLD_LUA)
        self._confirm_script = self.client.register_script(_CONFIRM_HOLD_LUA)
        self._snapshot_script = self.client.register_script(_CLEANUP_AND_SNAPSHOT_LUA)
        self._release_confirmed_script = self.client.register_script(_RELEASE_CONFIRMED_LUA)

    def inventory_snapshot(self, *, flight_instance_id: int, cabin_class: str, cabin_capacity: int) -> InventorySnapshot:
        confirmed_key, held_key, index_key, qty_key = self._cabin_keys(flight_instance_id, cabin_class)
        confirmed_count, held_count = self._snapshot_script(
            keys=[confirmed_key, held_key, index_key, qty_key],
            args=[int(timezone.now().timestamp())],
        )
        confirmed = int(confirmed_count)
        held = int(held_count)
        available = max(cabin_capacity - confirmed - held, 0)
        return InventorySnapshot(
            flight_instance_id=flight_instance_id,
            cabin_class=cabin_class,
            cabin_capacity=cabin_capacity,
            confirmed_count=confirmed,
            held_count=held,
            available=available,
            source=self.source,
            is_real_time=True,
            consistency=self.consistency,
        )

    def create_hold(
        self,
        *,
        hold_id: str,
        flight_instance_id: int,
        cabin_class: str,
        quantity: int,
        cabin_capacity: int,
        ttl_seconds: int,
        detail_payload: dict[str, Any],
    ) -> dict[str, Any]:
        confirmed_key, held_key, index_key, qty_key = self._cabin_keys(flight_instance_id, cabin_class)
        detail_key = self._detail_key(hold_id)
        result = self._create_script(
            keys=[confirmed_key, held_key, index_key, qty_key, detail_key],
            args=[
                int(timezone.now().timestamp()),
                int(ttl_seconds),
                hold_id,
                int(quantity),
                int(cabin_capacity),
                json.dumps(detail_payload, separators=(",", ":"), ensure_ascii=False),
            ],
        )
        created, available, confirmed_count, held_count, expires_at_epoch = [int(item) for item in result]
        return {
            "created": bool(created),
            "available": max(available, 0),
            "confirmed_count": confirmed_count,
            "held_count": held_count,
            "expires_at_epoch": expires_at_epoch or None,
        }

    def get_hold(self, hold_id: str) -> dict[str, Any] | None:
        detail_key = self._detail_key(hold_id)
        payload = self.client.get(detail_key)
        if payload is None:
            return None
        clone = json.loads(payload)
        ttl = int(self.client.ttl(detail_key))
        if ttl <= 0:
            return None
        clone["remaining_seconds"] = ttl
        return clone

    def release_hold(self, hold_id: str) -> dict[str, Any] | None:
        current = self.get_hold(hold_id)
        if current is None:
            return None
        flight_instance_id = int(current["flight"]["flight_instance_id"])
        cabin_class = current["request"]["cabin_class"]
        _, held_key, index_key, qty_key = self._cabin_keys(flight_instance_id, cabin_class)
        detail_key = self._detail_key(hold_id)
        released_quantity, held_after = self._release_script(
            keys=[held_key, index_key, qty_key, detail_key],
            args=[hold_id],
        )
        if int(released_quantity) <= 0:
            return None
        return {
            "hold_id": hold_id,
            "released_quantity": int(released_quantity),
            "held_after": int(held_after),
        }

    def confirm_hold(self, hold_id: str) -> dict[str, Any] | None:
        current = self.get_hold(hold_id)
        if current is not None:
            flight_instance_id = int(current["flight"]["flight_instance_id"])
            cabin_class = current["request"]["cabin_class"]
        else:
            consumed_payload = self.client.get(self._consumed_key(hold_id))
            if consumed_payload is not None:
                return {
                    "hold_id": hold_id,
                    "confirmed": False,
                    "already_confirmed": True,
                    "confirmed_quantity": int(consumed_payload),
                }
            return None

        confirmed_key, held_key, index_key, qty_key = self._cabin_keys(flight_instance_id, cabin_class)
        detail_key = self._detail_key(hold_id)
        consumed_key = self._consumed_key(hold_id)
        status_code, quantity, confirmed_after, held_after = self._confirm_script(
            keys=[confirmed_key, held_key, index_key, qty_key, detail_key, consumed_key],
            args=[hold_id, int(timezone.now().timestamp()), HOLD_CONSUMED_TTL_SECONDS],
        )
        status_code = int(status_code)
        quantity = int(quantity)
        if status_code == 0:
            return None
        if status_code == 2:
            return {
                "hold_id": hold_id,
                "confirmed": False,
                "already_confirmed": True,
                "confirmed_quantity": quantity,
                "confirmed_count": int(confirmed_after),
                "held_after": int(held_after),
            }
        return {
            "hold_id": hold_id,
            "confirmed": True,
            "already_confirmed": False,
            "confirmed_quantity": quantity,
            "confirmed_count": int(confirmed_after),
            "held_after": int(held_after),
        }

    def release_confirmed(self, *, flight_instance_id: int, cabin_class: str, quantity: int) -> dict[str, Any]:
        confirmed_key, _, _, _ = self._cabin_keys(flight_instance_id, cabin_class)
        released, confirmed_after = self._release_confirmed_script(keys=[confirmed_key], args=[int(quantity)])
        if int(released) == 0 and int(quantity) > 0:
            raise ValidationError("confirmed inventory is lower than requested release quantity")
        confirmed_before = int(confirmed_after) + int(quantity) if int(quantity) > 0 else int(confirmed_after)
        return {
            "released_quantity": int(quantity),
            "confirmed_before": confirmed_before,
            "confirmed_after": int(confirmed_after),
        }

    @staticmethod
    def _cabin_keys(flight_instance_id: int, cabin_class: str) -> tuple[str, str, str, str]:
        prefix = f"inventory:{flight_instance_id}:{cabin_class}"
        return (
            f"{prefix}:confirmed",
            f"{prefix}:held",
            f"{prefix}:hold_index",
            f"{prefix}:hold_qty",
        )

    @staticmethod
    def _detail_key(hold_id: str) -> str:
        return f"inventory:hold:detail:{hold_id}"

    @staticmethod
    def _consumed_key(hold_id: str) -> str:
        return f"inventory:hold:consumed:{hold_id}"


class InventoryBackendFactory:
    _cached_signature: tuple[str, str] | None = None
    _cached_backend: InventoryBackend | None = None

    @classmethod
    def get_backend(cls) -> InventoryBackend:
        hold_backend = (getattr(settings, "HOLD_BACKEND", "auto") or "auto").lower()
        redis_url = getattr(settings, "HOLD_REDIS_URL", "") or getattr(settings, "REDIS_CACHE_URL", "")
        signature = (hold_backend, redis_url)

        if cls._cached_backend is not None and cls._cached_signature == signature:
            return cls._cached_backend

        if hold_backend == "local":
            backend: InventoryBackend = LocalCacheInventoryBackend()
        elif hold_backend in {"redis", "auto"} and redis_url:
            try:
                client = Redis.from_url(redis_url, decode_responses=True)
                client.ping()
                backend = RedisInventoryBackend(client)
            except RedisError:
                if hold_backend == "redis":
                    raise
                backend = LocalCacheInventoryBackend()
        else:
            backend = LocalCacheInventoryBackend()

        cls._cached_signature = signature
        cls._cached_backend = backend
        return backend


class InventoryReadService:
    @classmethod
    def snapshot_for_instance(
        cls,
        *,
        flight_instance: FlightInstance,
        cabin_class: str,
        cabin_capacity: int | None = None,
    ) -> InventorySnapshot:
        if cabin_capacity is None:
            cabin_capacity, _ = CabinCapacityService.capacity_for_instance(flight_instance, cabin_class)
        backend = InventoryBackendFactory.get_backend()
        return backend.inventory_snapshot(
            flight_instance_id=flight_instance.id,
            cabin_class=cabin_class,
            cabin_capacity=cabin_capacity,
        )


class InventoryHoldService:
    @classmethod
    def create_from_offer_payload(cls, offer_payload: dict[str, Any], *, member: Any | None = None) -> dict[str, Any]:
        with observe_business_operation("hold_create"):
            remaining_seconds = int(offer_payload.get("remaining_seconds") or 0)
            if remaining_seconds <= 0:
                record_hold_operation(action="create", result="expired_offer")
                record_business_event(event="hold_create", result="expired_offer")
                raise ValidationError("offer has expired and cannot be held")
            if offer_payload.get("status") != "ACTIVE":
                record_hold_operation(action="create", result="invalid_offer_status")
                record_business_event(event="hold_create", result="invalid_offer_status")
                raise ValidationError("only ACTIVE offers can be held")

            request_payload = dict(offer_payload["request"])
            seated_travelers = int(request_payload.get("seated_travelers") or 0)
            if seated_travelers <= 0:
                record_hold_operation(action="create", result="invalid_request")
                record_business_event(event="hold_create", result="invalid_request")
                raise ValidationError("cannot hold an offer without seated travelers")

            flight_snapshot = dict(offer_payload["flight"])
            flight_instance_id = int(flight_snapshot["flight_instance_id"])
            cabin_class = request_payload["cabin_class"]
            cabin_capacity = int(offer_payload["inventory"]["cabin_capacity"])
            ttl_seconds = int(getattr(settings, "HOLD_TTL_SECONDS", 900))
            hold_id = f"hld_{uuid4().hex[:24]}"
            now = timezone.now()
            expires_at = now + timedelta(seconds=ttl_seconds)

            backend = InventoryBackendFactory.get_backend()
            detail_payload = {
                "hold_id": hold_id,
                "status": HOLD_STATUS_HELD,
                "created_at": now.isoformat(),
                "expires_at": expires_at.isoformat(),
                "remaining_seconds": ttl_seconds,
                "offer_id": offer_payload["offer_id"],
                "currency": offer_payload["currency"],
                "member": {
                    "id": getattr(member, "id", None),
                    "mobile": getattr(member, "mobile", ""),
                },
                "flight": flight_snapshot,
                "request": request_payload,
                "pricing_snapshot": {
                    "grand_total": offer_payload["pricing"]["grand_total"],
                    "fare_subtotal": offer_payload["pricing"]["fare_subtotal"],
                    "tax_subtotal": offer_payload["pricing"]["tax_subtotal"],
                    "fee_subtotal": offer_payload["pricing"]["fee_subtotal"],
                    "ancillary_subtotal": offer_payload["pricing"]["ancillary_subtotal"],
                },
                "fare_rules_snapshot": offer_payload.get("fare_rules_snapshot") or {},
            }

            result = backend.create_hold(
                hold_id=hold_id,
                flight_instance_id=flight_instance_id,
                cabin_class=cabin_class,
                quantity=seated_travelers,
                cabin_capacity=cabin_capacity,
                ttl_seconds=ttl_seconds,
                detail_payload=detail_payload,
            )
            if not result["created"]:
                record_hold_operation(action="create", result="insufficient_inventory")
                record_business_event(event="hold_create", result="insufficient_inventory")
                raise ValidationError(
                    f"insufficient inventory to hold requested seats; available={result['available']}"
                )

            payload = dict(detail_payload)
            payload["inventory_after_hold"] = {
                "flight_instance_id": flight_instance_id,
                "cabin_class": cabin_class,
                "cabin_capacity": cabin_capacity,
                "requested_quantity": seated_travelers,
                "confirmed_count": int(result["confirmed_count"]),
                "held_count": int(result["held_count"]),
                "available": int(result["available"]),
                "source": backend.source,
                "is_real_time": True,
                "consistency": backend.consistency,
            }
            payload["remaining_seconds"] = ttl_seconds
            record_hold_operation(action="create", result="success")
            record_business_event(event="hold_create", result="success")
            return payload

    @classmethod
    def get_hold(cls, hold_id: str) -> dict[str, Any]:
        backend = InventoryBackendFactory.get_backend()
        payload = backend.get_hold(hold_id)
        if payload is None:
            raise NotFound("hold not found or expired")
        return payload

    @classmethod
    def release_hold(cls, hold_id: str) -> dict[str, Any]:
        with observe_business_operation("hold_release"):
            current = cls.get_hold(hold_id)
            backend = InventoryBackendFactory.get_backend()
            result = backend.release_hold(hold_id)
            if result is None:
                record_hold_operation(action="release", result="not_found")
                record_business_event(event="hold_release", result="not_found")
                raise NotFound("hold not found or already expired")
            record_hold_operation(action="release", result="success")
            record_business_event(event="hold_release", result="success")
            return {
                "hold_id": hold_id,
                "status": HOLD_STATUS_RELEASED,
                "offer_id": current["offer_id"],
                "released_quantity": int(result["released_quantity"]),
                "released_at": timezone.now().isoformat(),
                "flight": current["flight"],
                "request": current["request"],
            }

    @classmethod
    def confirm_hold(cls, hold_id: str) -> dict[str, Any]:
        with observe_business_operation("hold_confirm"):
            backend = InventoryBackendFactory.get_backend()
            result = backend.confirm_hold(hold_id)
            if result is None:
                record_hold_operation(action="confirm", result="not_found")
                record_business_event(event="hold_confirm", result="not_found")
                raise NotFound("hold not found or expired; cannot confirm inventory")
            outcome = "already_confirmed" if result.get("already_confirmed") else "success"
            record_hold_operation(action="confirm", result=outcome)
            record_business_event(event="hold_confirm", result=outcome)
            return {
                "hold_id": hold_id,
                "status": "CONFIRMED",
                "confirmed": bool(result.get("confirmed", False)),
                "already_confirmed": bool(result.get("already_confirmed", False)),
                "confirmed_quantity": int(result.get("confirmed_quantity") or 0),
                "confirmed_count": int(result.get("confirmed_count") or 0),
                "confirmed_at": timezone.now().isoformat(),
            }

    @classmethod
    def release_confirmed_inventory(
        cls,
        *,
        flight_instance_id: int,
        cabin_class: str,
        quantity: int,
    ) -> dict[str, Any]:
        backend = InventoryBackendFactory.get_backend()
        result = backend.release_confirmed(
            flight_instance_id=flight_instance_id,
            cabin_class=cabin_class,
            quantity=int(quantity),
        )
        return {
            "flight_instance_id": flight_instance_id,
            "cabin_class": cabin_class,
            "released_quantity": int(result.get("released_quantity") or 0),
            "confirmed_before": int(result.get("confirmed_before") or 0),
            "confirmed_after": int(result.get("confirmed_after") or 0),
            "released_at": timezone.now().isoformat(),
        }


class FlightInstanceLookupService:
    @classmethod
    def get_instance_for_sale(cls, flight_instance_id: int) -> FlightInstance:
        try:
            instance = (
                FlightInstance.objects.select_related(
                    "flight",
                    "flight__route",
                    "flight__route__origin",
                    "flight__route__destination",
                    "flight__aircraft",
                )
                .get(id=flight_instance_id)
            )
        except FlightInstance.DoesNotExist as exc:
            raise ValidationError("flight_instance_id not found") from exc

        if instance.status != FlightInstanceStatus.SCHEDULED:
            raise ValidationError("only scheduled flights can be sold")
        if not instance.flight.active or not instance.flight.route.active:
            raise ValidationError("flight is not available for sale")
        return instance
