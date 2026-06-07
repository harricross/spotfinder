from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from time import time
from typing import Any, Callable, TypeVar


T = TypeVar("T")

# Sentinel TTL used when falling back to cached data after a live fetch fails or no
# subscription is available. It is effectively infinite (~31 years) so any cached
# entry is accepted regardless of age; the age is still reported to the caller.
STALE_OK_TTL_SECONDS = 1_000_000_000


def default_cache_path() -> Path:
    return Path.home() / ".cache" / "skufinder" / "cache.json"


def read_cache(path: Path, key: str, ttl_seconds: int) -> tuple[list[dict[str, Any]] | None, float | None]:
    if ttl_seconds <= 0 or not path.exists():
        return None, None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        entry = payload.get(key)
        if not entry:
            return None, None
        age = time() - float(entry["created_at"])
        if age > ttl_seconds:
            return None, age
        return list(entry["items"]), age
    except (OSError, ValueError, TypeError, KeyError):
        return None, None


def write_cache(path: Path, key: str, items: list[Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {}
    if path.exists():
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            payload = {}
    payload[key] = {
        "created_at": time(),
        "items": [asdict(item) if hasattr(item, "__dataclass_fields__") else item for item in items],
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def hydrate(items: list[dict[str, Any]], factory: Callable[..., T]) -> list[T]:
    return [factory(**item) for item in items]
