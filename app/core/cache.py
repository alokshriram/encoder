"""Cache service with Redis backend and in-memory fallback.

When Redis is unavailable or caching is disabled, operates as a no-op
so the application continues to work without caching.
"""

import hashlib
import json
import logging
from typing import Any

from app.core.config import settings

logger = logging.getLogger(__name__)

# TTL constants (seconds)
SEARCH_TTL = 300  # 5 minutes
CODE_DETAIL_TTL = 3600  # 1 hour
TREE_TTL = 3600  # 1 hour

_redis_client = None


async def _get_redis():
    """Lazily connect to Redis."""
    global _redis_client
    if _redis_client is not None:
        return _redis_client

    if not settings.cache_enabled:
        return None

    try:
        import redis.asyncio as aioredis

        _redis_client = aioredis.from_url(
            settings.redis_url,
            decode_responses=True,
            socket_connect_timeout=2,
        )
        # Test connection
        await _redis_client.ping()
        logger.info("Connected to Redis at %s", settings.redis_url)
        return _redis_client
    except Exception:
        logger.warning("Redis unavailable, caching disabled")
        _redis_client = None
        return None


def _make_key(prefix: str, *parts: str) -> str:
    """Build a cache key."""
    raw = ":".join([prefix] + list(parts))
    if len(raw) > 200:
        hashed = hashlib.md5(raw.encode()).hexdigest()
        return f"{prefix}:{hashed}"
    return raw


class CacheService:
    """Cache service with get/set/delete operations."""

    async def get(self, key: str) -> Any | None:
        """Get a cached value. Returns None on miss or error."""
        client = await _get_redis()
        if not client:
            return None
        try:
            value = await client.get(key)
            if value is not None:
                return json.loads(value)
        except Exception:
            logger.debug("Cache get failed for key=%s", key)
        return None

    async def set(self, key: str, value: Any, ttl: int = 300) -> None:
        """Set a cached value with TTL in seconds."""
        client = await _get_redis()
        if not client:
            return
        try:
            await client.set(key, json.dumps(value, default=str), ex=ttl)
        except Exception:
            logger.debug("Cache set failed for key=%s", key)

    async def delete(self, key: str) -> None:
        """Delete a cached value."""
        client = await _get_redis()
        if not client:
            return
        try:
            await client.delete(key)
        except Exception:
            logger.debug("Cache delete failed for key=%s", key)

    async def invalidate_pattern(self, pattern: str) -> None:
        """Delete all keys matching a pattern."""
        client = await _get_redis()
        if not client:
            return
        try:
            keys = []
            async for key in client.scan_iter(match=pattern):
                keys.append(key)
            if keys:
                await client.delete(*keys)
        except Exception:
            logger.debug("Cache invalidate failed for pattern=%s", pattern)

    @staticmethod
    def search_key(system: str, query: str, **kwargs) -> str:
        parts = [system, query] + [f"{k}={v}" for k, v in sorted(kwargs.items()) if v is not None]
        return _make_key("search", *parts)

    @staticmethod
    def code_key(system: str, code: str, version: str | None = None) -> str:
        parts = [system, code]
        if version:
            parts.append(version)
        return _make_key("code", *parts)

    @staticmethod
    def tree_key(system: str, entry_code: str) -> str:
        return _make_key("tree", system, entry_code)


cache = CacheService()
