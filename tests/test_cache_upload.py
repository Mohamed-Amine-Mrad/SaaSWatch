import json
from unittest.mock import Mock

import pytest
from pymongo.errors import ConnectionFailure

from app.services import upload_service


@pytest.fixture
def dependencies(monkeypatch):
    client = Mock()
    collection = Mock()
    invalidate = Mock(return_value=1)
    post = Mock()

    monkeypatch.setattr(
        upload_service,
        "get_mongodb_collection",
        lambda: (client, collection)
    )

    monkeypatch.setattr(
        upload_service,
        "invalidate_search_cache",
        invalidate
    )

    monkeypatch.setattr(
        upload_service.requests,
        "post",
        post
    )

    return collection, invalidate, post


VALID_RECORD = {
    "timestamp": "2026-12-09T08:00:00Z",
    "level": "INFO",
    "message": "Cache invalidation test"
}


@pytest.mark.parametrize(
    "records,expected_status,should_invalidate",
    [
        ([VALID_RECORD], "accepted", True),
        ([VALID_RECORD, {}], "partial", True),
        ([{}], "rejected", False)
    ]
)
def test_upload_invalidation(
    dependencies,
    records,
    expected_status,
    should_invalidate
):
    collection, invalidate, post = dependencies

    result = upload_service.process_upload(
        "test.json",
        json.dumps(records).encode(),
        "json"
    )

    assert result["status"] == expected_status

    if should_invalidate:
        invalidate.assert_called_once()
    else:
        invalidate.assert_not_called()


def test_invalidation_before_mongodb_failure(dependencies):
    collection, invalidate, post = dependencies

    def fail_insert(*args, **kwargs):
        invalidate.assert_called_once()
        raise ConnectionFailure("MongoDB unavailable")

    collection.insert_one.side_effect = fail_insert

    with pytest.raises(ConnectionFailure):
        upload_service.process_upload(
            "test.json",
            json.dumps([VALID_RECORD]).encode(),
            "json"
        )


def test_upload_logstash_failure(dependencies):
    collection, invalidate, post = dependencies

    post.side_effect = (
        upload_service.requests.ConnectionError()
    )

    result = upload_service.process_upload(
        "test.json",
        json.dumps([VALID_RECORD]).encode(),
        "json"
    )

    assert result["status"] == "rejected"
    invalidate.assert_not_called()
