from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest

from app import create_app
from app.services import search_history_service


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True

    with app.test_client() as client:
        yield client


def test_search_history_recording(client, monkeypatch):
    recorder = MagicMock()

    monkeypatch.setattr(
        "app.routes.logs.save_search_history",
        recorder
    )

    monkeypatch.setattr(
        "app.routes.logs.search_logs",
        lambda **kwargs: {
            "total": 25,
            "page": kwargs["page"],
            "per_page": kwargs["per_page"],
            "total_pages": 3,
            "logs": []
        }
    )

    response = client.get(
        "/api/v1/logs?source=csv&level=ERROR&page=2&per_page=10"
    )

    assert response.status_code == 200

    recorder.assert_called_once()

    document = recorder.call_args.args[0]

    assert document["source"] == "csv"
    assert document["level"] == "ERROR"
    assert document["page"] == 2
    assert document["per_page"] == 10
    assert document["total_results"] == 25


def test_search_history_retrieval(client, monkeypatch):
    monkeypatch.setattr(
        "app.routes.logs.get_search_history",
        lambda **kwargs: {
            "total": 1,
            "page": kwargs["page"],
            "per_page": kwargs["per_page"],
            "total_pages": 1,
            "searches": [
                {
                    "source": "csv",
                    "level": "ERROR",
                    "total_results": 25
                }
            ]
        }
    )

    response = client.get("/api/v1/search-history")

    assert response.status_code == 200
    assert response.json["status"] == "success"
    assert response.json["total"] == 1
    assert response.json["searches"][0]["level"] == "ERROR"


def test_search_history_pagination(client, monkeypatch):
    reader = MagicMock(return_value={
        "total": 50,
        "page": 2,
        "per_page": 10,
        "total_pages": 5,
        "searches": []
    })

    monkeypatch.setattr(
        "app.routes.logs.get_search_history",
        reader
    )

    response = client.get(
        "/api/v1/search-history?page=2&per_page=10"
    )

    assert response.status_code == 200
    assert response.json["page"] == 2
    assert response.json["total_pages"] == 5

    reader.assert_called_once_with(page=2, per_page=10)


@pytest.mark.parametrize("query", [
    "page=0",
    "page=-1",
    "page=abc",
    "per_page=0",
    "per_page=101"
])
def test_search_history_invalid_pagination(client, query):
    response = client.get(
        f"/api/v1/search-history?{query}"
    )

    assert response.status_code == 400


def test_save_search_history_service(monkeypatch):
    mongo_client = MagicMock()
    collection = MagicMock()

    monkeypatch.setattr(
        search_history_service,
        "get_search_history_collection",
        lambda: (mongo_client, collection)
    )

    search_history_service.save_search_history({
        "source": "json",
        "level": "INFO",
        "total_results": 100
    })

    collection.insert_one.assert_called_once()

    document = collection.insert_one.call_args.args[0]

    assert document["source"] == "json"
    assert document["level"] == "INFO"
    assert document["total_results"] == 100
    assert isinstance(document["created_at"], datetime)
    assert document["created_at"].tzinfo == timezone.utc

    mongo_client.close.assert_called_once()


def test_get_search_history_service(monkeypatch):
    mongo_client = MagicMock()
    collection = MagicMock()

    collection.count_documents.return_value = 25

    cursor = collection.find.return_value
    cursor.sort.return_value = cursor
    cursor.skip.return_value = cursor
    cursor.limit.return_value = [
        {
            "source": "csv",
            "total_results": 10,
            "created_at": datetime(
                2026, 12, 9, tzinfo=timezone.utc
            )
        }
    ]

    monkeypatch.setattr(
        search_history_service,
        "get_search_history_collection",
        lambda: (mongo_client, collection)
    )

    result = search_history_service.get_search_history(
        page=2,
        per_page=10
    )

    assert result["total"] == 25
    assert result["page"] == 2
    assert result["total_pages"] == 3
    assert result["searches"][0]["source"] == "csv"

    assert isinstance(
        result["searches"][0]["created_at"], str
    )

    cursor.sort.assert_called_once_with("created_at", -1)
    cursor.skip.assert_called_once_with(10)
    cursor.limit.assert_called_once_with(10)

    mongo_client.close.assert_called_once()


def test_logs_when_mongodb_unavailable(client, monkeypatch):
    from pymongo.errors import ConnectionFailure

    monkeypatch.setattr(
        "app.routes.logs.search_logs",
        lambda **kwargs: {
            "total": 10,
            "page": 1,
            "per_page": 20,
            "total_pages": 1,
            "logs": []
        }
    )

    recorder = MagicMock(
        side_effect=ConnectionFailure("MongoDB unavailable")
    )

    monkeypatch.setattr(
        "app.routes.logs.save_search_history",
        recorder
    )

    response = client.get("/api/v1/logs")

    assert response.status_code == 200
    assert response.json["total"] == 10
    recorder.assert_called_once()


def test_search_history_mongodb_failure(client, monkeypatch):
    from pymongo.errors import ConnectionFailure

    monkeypatch.setattr(
        "app.routes.logs.get_search_history",
        MagicMock(
            side_effect=ConnectionFailure("MongoDB unavailable")
        )
    )

    response = client.get("/api/v1/search-history")

    assert response.status_code == 503
    assert response.json["error"] == "MongoDB is unavailable"


def test_upload_history_mongodb_failure(client, monkeypatch):
    from pymongo.errors import ConnectionFailure

    monkeypatch.setattr(
        "app.routes.upload.get_upload_history",
        MagicMock(
            side_effect=ConnectionFailure("MongoDB unavailable")
        )
    )

    response = client.get("/api/v1/uploads")

    assert response.status_code == 503
    assert response.json["error"] == "MongoDB is unavailable"


def test_upload_mongodb_failure(client, monkeypatch):
    from io import BytesIO
    from pymongo.errors import ConnectionFailure

    monkeypatch.setattr(
        "app.routes.upload.process_upload",
        MagicMock(
            side_effect=ConnectionFailure("MongoDB unavailable")
        )
    )

    response = client.post(
        "/api/v1/upload",
        data={
            "file": (BytesIO(b"{}"), "test.json")
        }
    )

    assert response.status_code == 503
    assert response.json["error"] == "MongoDB is unavailable"
    assert "warning" in response.json
