import json
import time
from typing import Any, Optional, Tuple
import redis.asyncio as aioredis
from backend.app.core.config import settings
from backend.app.core.logging import logger


class RedisService:
    """
    Async Redis Client with in-memory fallback for local resiliency.
    Provides caching, real-time pub/sub, rate-limiting, and telemetry buffer storage.
    """
    def __init__(self) -> None:
        self._client: Optional[aioredis.Redis] = None
        self._in_memory_store: dict[str, tuple[Any, Optional[float]]] = {}
        self._connected: bool = False
        self._last_failed_connect_ts: float = 0.0

    @property
    def is_connected(self) -> bool:
        return self._connected

    async def connect(self) -> bool:
        """Attempt connection to Redis server."""
        try:
            self._client = aioredis.from_url(
                settings.REDIS_URL,
                decode_responses=True,
                socket_timeout=0.8,
                socket_connect_timeout=0.8,
            )
            await self._client.ping()
            self._connected = True
            logger.info(f"Connected to Redis at {settings.REDIS_HOST}:{settings.REDIS_PORT}")
            return True
        except Exception as exc:
            self._connected = False
            self._last_failed_connect_ts = time.time()
            logger.warning(f"Redis not available ({str(exc)}). Operating with local in-memory buffer.")
            return False

    async def disconnect(self) -> None:
        """Close connection cleanly."""
        if self._client:
            await self._client.close()
            self._connected = False
            logger.info("Redis client disconnected.")

    async def check_health(self) -> Tuple[bool, str, float]:
        """
        Check actual Redis health and measure latency.
        Returns: (is_healthy, message, latency_ms)
        """
        start_time = time.perf_counter()
        if not self._client or not self._connected:
            # Avoid blocking every health check when Redis is known unreachable (15s cooldown)
            if self._last_failed_connect_ts and (time.time() - self._last_failed_connect_ts) < 15.0:
                return False, "Redis unreachable (in-memory buffer active)", 0.0
            connected = await self.connect()
            latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
            if connected and self._client:
                return True, "Redis operational", latency_ms
            return False, "Redis unreachable (in-memory buffer active)", latency_ms

        try:
            await self._client.ping()
            latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
            return True, "Redis operational", latency_ms
        except Exception as exc:
            latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
            self._connected = False
            return False, f"Redis ping failed: {str(exc)}", latency_ms

    async def set_json(self, key: str, value: Any, ttl_seconds: Optional[int] = None) -> bool:
        """Store a JSON serializable value."""
        data_str = json.dumps(value)
        if self._connected and self._client:
            try:
                await self._client.set(key, data_str, ex=ttl_seconds)
                return True
            except Exception:
                self._connected = False

        # In-memory fallback with TTL
        expires_at = time.time() + ttl_seconds if ttl_seconds else None
        self._in_memory_store[key] = (data_str, expires_at)
        return True

    async def get_json(self, key: str) -> Optional[Any]:
        """Retrieve and deserialize a JSON value."""
        if self._connected and self._client:
            try:
                val = await self._client.get(key)
                if val is not None:
                    return json.loads(val)
            except Exception:
                self._connected = False

        # In-memory fallback
        if key in self._in_memory_store:
            data_str, expires_at = self._in_memory_store[key]
            if expires_at and time.time() > expires_at:
                del self._in_memory_store[key]
                return None
            return json.loads(data_str)
        return None

    async def delete(self, key: str) -> bool:
        """Delete a key."""
        if self._connected and self._client:
            try:
                await self._client.delete(key)
            except Exception:
                pass
        self._in_memory_store.pop(key, None)
        return True


# Global singleton Redis service instance
redis_service = RedisService()
