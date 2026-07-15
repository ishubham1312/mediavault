"""
MediaVault Redis Service.
Manages Redis connections, job queue, and pub/sub for progress updates.
Falls back to in-memory implementation when Redis is unavailable.
"""

import json
import logging
import asyncio
from typing import Optional, Dict, Any, List
from collections import deque

from app.config import settings

logger = logging.getLogger("mediavault.redis")

# Try importing redis, fall back to in-memory if unavailable
try:
    import redis.asyncio as aioredis
    REDIS_AVAILABLE = True
except ImportError:
    REDIS_AVAILABLE = False
    logger.warning("redis package not installed, using in-memory fallback")


class InMemoryStore:
    """In-memory fallback when Redis is not available."""

    def __init__(self):
        self._data: Dict[str, str] = {}
        self._lists: Dict[str, deque] = {}
        self._subscribers: Dict[str, List[asyncio.Queue]] = {}

    async def set(self, key: str, value: str, ex: Optional[int] = None) -> None:
        self._data[key] = value

    async def get(self, key: str) -> Optional[str]:
        return self._data.get(key)

    async def delete(self, key: str) -> None:
        self._data.pop(key, None)
        self._lists.pop(key, None)

    async def incr(self, key: str) -> int:
        val = int(self._data.get(key, "0")) + 1
        self._data[key] = str(val)
        return val

    async def rpush(self, key: str, value: str) -> None:
        if key not in self._lists:
            self._lists[key] = deque()
        self._lists[key].append(value)

    async def lpush(self, key: str, value: str) -> None:
        if key not in self._lists:
            self._lists[key] = deque()
        self._lists[key].appendleft(value)

    async def blpop(self, key: str, timeout: int = 5) -> Optional[tuple]:
        # Poll with small sleeps to simulate blocking
        elapsed = 0
        while elapsed < timeout:
            if key in self._lists and len(self._lists[key]) > 0:
                val = self._lists[key].popleft()
                return (key, val)
            await asyncio.sleep(0.5)
            elapsed += 0.5
        return None

    async def llen(self, key: str) -> int:
        return len(self._lists.get(key, []))

    async def lrange(self, key: str, start: int, end: int) -> List[str]:
        lst = list(self._lists.get(key, []))
        return lst[start:end + 1]

    async def ltrim(self, key: str, start: int, end: int) -> None:
        if key in self._lists:
            lst = list(self._lists[key])
            self._lists[key] = deque(lst[start:end + 1])

    async def publish(self, channel: str, message: str) -> None:
        if channel in self._subscribers:
            for queue in self._subscribers[channel]:
                await queue.put(message)

    async def ping(self) -> bool:
        return True

    def pubsub(self) -> "InMemoryPubSub":
        return InMemoryPubSub(self)

    async def close(self) -> None:
        pass


class InMemoryPubSub:
    """In-memory pub/sub implementation."""

    def __init__(self, store: InMemoryStore):
        self._store = store
        self._queue: asyncio.Queue = asyncio.Queue()
        self._channels: List[str] = []

    async def subscribe(self, channel: str) -> None:
        self._channels.append(channel)
        if channel not in self._store._subscribers:
            self._store._subscribers[channel] = []
        self._store._subscribers[channel].append(self._queue)

    async def unsubscribe(self, *channels: str) -> None:
        for channel in (channels or self._channels):
            if channel in self._store._subscribers:
                try:
                    self._store._subscribers[channel].remove(self._queue)
                except ValueError:
                    pass

    async def get_message(self, ignore_subscribe_messages: bool = True, timeout: float = 1.0) -> Optional[Dict]:
        try:
            msg = await asyncio.wait_for(self._queue.get(), timeout=timeout)
            return {"type": "message", "data": msg}
        except asyncio.TimeoutError:
            return None

    async def close(self) -> None:
        await self.unsubscribe()


class RedisService:
    """Manages Redis operations for job queue and progress pub/sub."""

    def __init__(self):
        self._redis: Any = None
        self._pubsub_connections: Dict[str, Any] = {}
        self._using_memory = False

    async def connect(self) -> None:
        """Establish Redis connection, fall back to in-memory if unavailable."""
        if REDIS_AVAILABLE:
            try:
                self._redis = aioredis.from_url(
                    settings.REDIS_URL,
                    encoding="utf-8",
                    decode_responses=True,
                    max_connections=20,
                )
                await self._redis.ping()
                logger.info("Redis connection established")
                return
            except Exception as e:
                logger.warning(f"Redis connection failed: {e}")
                logger.info("Falling back to in-memory store")

        # Fall back to in-memory
        self._redis = InMemoryStore()
        self._using_memory = True
        logger.info("Using in-memory store (no Redis)")

    async def disconnect(self) -> None:
        """Close Redis connection."""
        if self._redis:
            for pubsub in self._pubsub_connections.values():
                await pubsub.unsubscribe()
                await pubsub.close()
            self._pubsub_connections.clear()
            await self._redis.close()
            logger.info("Connection closed")

    @property
    def redis(self) -> Any:
        if self._redis is None:
            raise RuntimeError("Redis not connected. Call connect() first.")
        return self._redis

    # --- Job Queue Operations ---

    async def enqueue_job(self, job_id: str, job_data: Dict[str, Any]) -> bool:
        queue_size = await self.redis.llen("download_queue")
        if queue_size >= settings.MAX_QUEUE_SIZE:
            logger.warning(f"Queue full ({queue_size}/{settings.MAX_QUEUE_SIZE})")
            return False

        await self.redis.set(f"job:{job_id}", json.dumps(job_data))
        await self.redis.rpush("download_queue", job_id)
        logger.info(f"Job {job_id} enqueued")
        return True

    async def dequeue_job(self, timeout: int = 5) -> Optional[str]:
        result = await self.redis.blpop("download_queue", timeout=timeout)
        if result:
            _, job_id = result
            return job_id
        return None

    async def get_job_data(self, job_id: str) -> Optional[Dict[str, Any]]:
        data = await self.redis.get(f"job:{job_id}")
        if data:
            return json.loads(data)
        return None

    async def update_job_status(self, job_id: str, status_data: Dict[str, Any]) -> None:
        await self.redis.set(f"job_status:{job_id}", json.dumps(status_data))
        await self.redis.publish(f"progress:{job_id}", json.dumps(status_data))

    async def get_job_status(self, job_id: str) -> Optional[Dict[str, Any]]:
        data = await self.redis.get(f"job_status:{job_id}")
        if data:
            return json.loads(data)
        return None

    # --- Pub/Sub Operations ---

    async def subscribe_progress(self, job_id: str) -> Any:
        pubsub = self.redis.pubsub()
        await pubsub.subscribe(f"progress:{job_id}")
        self._pubsub_connections[job_id] = pubsub
        return pubsub

    async def unsubscribe_progress(self, job_id: str) -> None:
        if job_id in self._pubsub_connections:
            pubsub = self._pubsub_connections.pop(job_id)
            await pubsub.unsubscribe(f"progress:{job_id}")
            await pubsub.close()

    # --- Rate Limiting ---

    async def check_rate_limit(self, ip: str) -> bool:
        key = f"rate_limit:{ip}"
        current = await self.redis.get(key)

        if current is None:
            await self.redis.set(key, "1", ex=60)
            return True

        count = int(current)
        if count >= settings.RATE_LIMIT:
            return False

        await self.redis.incr(key)
        return True

    async def get_queue_size(self) -> int:
        return await self.redis.llen("download_queue")


# Singleton instance
redis_service = RedisService()
