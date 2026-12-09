import hashlib
import json
import logging
import os

from redis import Redis
from redis.exceptions import RedisError


logger = logging.getLogger(__name__)

CACHE_PREFIX = "saaswatch:search:"
CACHE_TTL = int(os.getenv("CACHE_TTL_SECONDS", "60"))


def get_redis_client():
    return Redis.from_url(
        os.getenv("REDIS_URL", "redis://redis:6379/0"),
        decode_responses=True,
        socket_connect_timeout=1,
        socket_timeout=1
    )


def generate_cache_key(params):
    serialized = json.dumps(
        params,
        sort_keys=True,
        separators=(",", ":")
    )

    digest = hashlib.sha256(
        serialized.encode("utf-8")
    ).hexdigest()

    return f"{CACHE_PREFIX}{digest}"


def get_cached_result(key):
    try:
        with get_redis_client() as client:
            cached = client.get(key)

            if cached is not None:
                return json.loads(cached)

    except (RedisError, ValueError) as exc:
        logger.warning("Cache read failed: %s", exc)

    return None


def cache_result(key, result):
    try:
        with get_redis_client() as client:
            client.setex(
                key,
                CACHE_TTL,
                json.dumps(result)
            )

        return True

    except (RedisError, TypeError, ValueError) as exc:
        logger.warning("Cache write failed: %s", exc)
        return False


def invalidate_search_cache():
    try:
        with get_redis_client() as client:
            deleted = 0

            for key in client.scan_iter(
                match=f"{CACHE_PREFIX}*",
                count=100
            ):
                deleted += client.delete(key)

            return deleted

    except RedisError as exc:
        logger.warning("Cache invalidation failed: %s", exc)
        return 0
