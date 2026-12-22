"""Redis cache client with automatic in-memory fallback for local/test runs."""

from datetime import datetime, timedelta, timezone
from functools import lru_cache
from threading import Lock
from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class CacheClient:
    """Unified cache interface backed by Redis when available, else thread-safe memory."""

    def __init__(self, redis_url: str):
        self._memory: dict[str, tuple[str, datetime | None]] = {}
        self._lock = Lock()
        self._redis = None
        if not redis_url or not redis_url.strip():
            logger.info("REDIS_URL not configured; using thread-safe in-memory cache fallback.")
            return
        try:
            import redis

            client = redis.Redis.from_url(redis_url, decode_responses=True, socket_connect_timeout=1)
            client.ping()
            self._redis = client
        except Exception:
            logger.info("Redis unavailable at %s; using in-memory cache fallback.", redis_url)

    @property
    def is_redis_connected(self) -> bool:
        return self._redis is not None

    def get(self, key: str) -> str | None:
        if self._redis is not None:
            try:
                return self._redis.get(key)
            except Exception:
                pass
        with self._lock:
            entry = self._memory.get(key)
            if not entry:
                return None
            value, expires_at = entry
            if expires_at and datetime.now(timezone.utc) > expires_at:
                del self._memory[key]
                return None
            return value

    def set(self, key: str, value: Any, ttl_seconds: int | None = None) -> None:
        str_val = str(value)
        if self._redis is not None:
            try:
                self._redis.set(key, str_val, ex=ttl_seconds)
                return
            except Exception:
                pass
        with self._lock:
            expires_at = (
                datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds) if ttl_seconds else None
            )
            self._memory[key] = (str_val, expires_at)

    def incr(self, key: str, ttl_seconds: int = 60) -> int:
        if self._redis is not None:
            try:
                pipe = self._redis.pipeline()
                pipe.incr(key)
                pipe.expire(key, ttl_seconds)
                result = pipe.execute()
                return int(result[0])
            except Exception:
                pass
        with self._lock:
            current = self._memory.get(key)
            now = datetime.now(timezone.utc)
            if current and (current[1] is None or now <= current[1]):
                val = int(current[0]) + 1
                exp = current[1]
            else:
                val = 1
                exp = now + timedelta(seconds=ttl_seconds)
            self._memory[key] = (str(val), exp)
            return val


@lru_cache
def get_cache_client() -> CacheClient:
    return CacheClient(get_settings().redis_url)
