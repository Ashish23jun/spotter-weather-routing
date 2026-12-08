"""Thin, typed wrapper over Django's cache (in-process by default, Redis via REDIS_URL)."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from django.core.cache import cache


def make_key(namespace: str, *parts: Any) -> str:
    """Stable, short cache key from JSON-serialisable parts."""
    digest = hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()
    return f"wtr:{namespace}:{digest[:32]}"


def get(key: str) -> Any:
    """The cached value, or ``None`` when absent (never cache ``None`` itself)."""
    return cache.get(key)


def put(key: str, value: Any, ttl_s: int) -> None:
    cache.set(key, value, ttl_s)


def get_many(keys: list[str]) -> dict[str, Any]:
    return cache.get_many(keys)


def set_many(values: dict[str, Any], ttl_s: int) -> None:
    cache.set_many(values, ttl_s)


def flag(key: str) -> bool:
    return bool(cache.get(key, False))


def set_flag(key: str, ttl_s: int) -> None:
    cache.set(key, True, ttl_s)
