import json
from unittest.mock import MagicMock

import pytest
from redis.exceptions import ConnectionError

from app.services import cache_service as cache


@pytest.fixture
def redis_client(monkeypatch):
    client = MagicMock()
    client.__enter__.return_value = client

    monkeypatch.setattr(
        cache, "get_redis_client", lambda: client
    )

    return client


def test_cache_key_deterministic():
    first = {"level": "ERROR", "page": 1}
    second = {"page": 1, "level": "ERROR"}

    assert cache.generate_cache_key(first) == (
        cache.generate_cache_key(second)
    )


def test_different_queries_have_different_keys():
    assert cache.generate_cache_key(
        {"level": "ERROR"}
    ) != cache.generate_cache_key(
        {"level": "INFO"}
    )


def test_cache_hit(redis_client):
    result = {"total": 10, "logs": []}
    redis_client.get.return_value = json.dumps(result)

    assert cache.get_cached_result("test-key") == result


def test_cache_miss(redis_client):
    redis_client.get.return_value = None

    assert cache.get_cached_result("test-key") is None


def test_cache_write_with_expiration(redis_client):
    result = {"total": 10, "logs": []}

    assert cache.cache_result("test-key", result) is True

    redis_client.setex.assert_called_once_with(
        "test-key",
        cache.CACHE_TTL,
        json.dumps(result)
    )


def test_invalid_cached_json(redis_client):
    redis_client.get.return_value = "invalid-json"

    assert cache.get_cached_result("test-key") is None


def test_redis_read_failure(redis_client):
    redis_client.get.side_effect = ConnectionError()

    assert cache.get_cached_result("test-key") is None


def test_redis_write_failure(redis_client):
    redis_client.setex.side_effect = ConnectionError()

    assert cache.cache_result("test-key", {}) is False


def test_cache_invalidation(redis_client):
    redis_client.scan_iter.return_value = [
        "saaswatch:search:key1",
        "saaswatch:search:key2"
    ]
    redis_client.delete.return_value = 1

    assert cache.invalidate_search_cache() == 2

    redis_client.scan_iter.assert_called_once_with(
        match="saaswatch:search:*",
        count=100
    )


def test_invalidation_failure(redis_client):
    redis_client.scan_iter.side_effect = ConnectionError()

    assert cache.invalidate_search_cache() == 0
