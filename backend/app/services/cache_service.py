import json
import hashlib
from typing import Any, Optional

import redis.asyncio as redis

from app.config import get_settings

# Redis client instance
redis_client: Optional[redis.Redis] = None


async def init_redis():
    """Initialize Redis connection."""
    global redis_client
    settings = get_settings()
    redis_client = redis.from_url(
        settings.redis_url,
        encoding="utf-8",
        decode_responses=True,
    )
    # Test connection
    await redis_client.ping()


async def close_redis():
    """Close Redis connection."""
    global redis_client
    if redis_client:
        await redis_client.close()


def get_redis() -> redis.Redis:
    """Get Redis client instance."""
    if not redis_client:
        raise RuntimeError("Redis not initialized. Call init_redis() first.")
    return redis_client


async def cache_get(key: str) -> Optional[Any]:
    """Get value from cache."""
    client = get_redis()
    value = await client.get(key)
    if value:
        return json.loads(value)
    return None


async def cache_set(key: str, value: Any, ttl: int = 300) -> None:
    """Set value in cache with TTL."""
    client = get_redis()
    await client.setex(key, ttl, json.dumps(value))


async def cache_delete(key: str) -> None:
    """Delete key from cache."""
    client = get_redis()
    await client.delete(key)


async def cache_delete_pattern(pattern: str) -> None:
    """Delete all keys matching pattern."""
    client = get_redis()
    async for key in client.scan_iter(match=pattern):
        await client.delete(key)


def generate_text_hash(text: str) -> str:
    """Generate hash for text (used for caching inference results)."""
    return hashlib.sha256(text.encode()).hexdigest()[:16]


# Cache key builders
class CacheKeys:
    """Cache key patterns."""

    @staticmethod
    def today_sentiment() -> str:
        return "sentiment:today"

    @staticmethod
    def history(days: int) -> str:
        return f"sentiment:history:{days}"

    @staticmethod
    def forecast(days: int) -> str:
        return f"sentiment:forecast:{days}"

    @staticmethod
    def inference(text_hash: str) -> str:
        return f"finbert:hash:{text_hash}"

    @staticmethod
    def rate_limit(identifier: str) -> str:
        return f"rate_limit:{identifier}"


async def check_rate_limit(identifier: str, max_requests: int = 60, window_seconds: int = 60) -> bool:
    """
    Check if we're within rate limits using Redis counter.

    Args:
        identifier: Unique identifier for the rate limit (e.g., "news_scraper")
        max_requests: Maximum requests allowed in the window
        window_seconds: Time window in seconds

    Returns:
        True if request is allowed, False if rate limited
    """
    client = get_redis()
    key = CacheKeys.rate_limit(identifier)

    # Get current count
    current = await client.get(key)

    if current is None:
        # First request in window - set counter with expiry
        await client.setex(key, window_seconds, 1)
        return True

    if int(current) >= max_requests:
        # Rate limited
        return False

    # Increment counter
    await client.incr(key)
    return True


async def get_rate_limit_status(identifier: str) -> dict:
    """
    Get current rate limit status.

    Returns:
        Dict with current count and TTL
    """
    client = get_redis()
    key = CacheKeys.rate_limit(identifier)

    current = await client.get(key)
    ttl = await client.ttl(key)

    return {
        "current_requests": int(current) if current else 0,
        "ttl_seconds": ttl if ttl > 0 else 0,
    }