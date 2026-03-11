from __future__ import annotations

"""Helpers for coarse-grained cache invalidation.

For Milestone 1 we keep search-result invalidation intentionally simple:
- Each logical cache family (for example `flight_search`) has a shared integer version.
- Search keys embed the current version.
- When upstream supply data changes, we increment the version instead of trying to
  delete an unknown set of wildcard keys.

This works well with Redis and keeps the implementation small enough for an early-stage project.
"""

from django.core.cache import cache


_VERSION_KEY_PREFIX = "cache_version"


def _key(namespace: str) -> str:
    return f"{_VERSION_KEY_PREFIX}:{namespace}"


def get_cache_version(namespace: str, *, default: int = 1) -> int:
    value = cache.get(_key(namespace))
    if value is None:
        cache.set(_key(namespace), default, timeout=None)
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        cache.set(_key(namespace), default, timeout=None)
        return default


def bump_cache_version(namespace: str) -> int:
    key = _key(namespace)
    current = get_cache_version(namespace)
    try:
        return cache.incr(key)
    except ValueError:
        # Key disappeared between get and incr; rebuild from the last observed value.
        new_value = current + 1
        cache.set(key, new_value, timeout=None)
        return new_value
    except NotImplementedError:
        # Some local/dev cache backends may not support incr.
        new_value = current + 1
        cache.set(key, new_value, timeout=None)
        return new_value
