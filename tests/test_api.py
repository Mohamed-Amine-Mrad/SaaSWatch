import json
from io import BytesIO

import pytest

from app import create_app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(
        "app.routes.logs.save_search_history",
        lambda data: None
    )

    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client


# =========================
# HEALTH TESTS
# =========================

def test_health_success(client, monkeypatch):
    monkeypatch.setattr(
        "app.routes.health.check_dependencies",
        lambda: {
            "elasticsearch": "up",
            "mongodb": "up",
            "redis": "up",
            "logstash": "up"
        }
    )

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json["status"] == "healthy"


def test_health_degraded(client, monkeypatch):
    monkeypatch.setattr(
        "app.routes.health.check_dependencies",
        lambda: {"elasticsearch": "down"}
    )

    response = client.get("/health")

    assert response.status_code == 503
    assert response.json["status"] == "degraded"


# =========================
# LOGS TESTS
# =========================

def test_logs_success(client, monkeypatch):
    monkeypatch.setattr(
        "app.routes.logs.search_logs",
        lambda **kwargs: {
            "total": 10,
            "page": kwargs["page"],
            "per_page": kwargs["per_page"],
            "total_pages": 2,
            "logs": [{"message": "Test log"}]
        }
    )

    response = client.get("/api/v1/logs")

    assert response.status_code == 200
    assert response.json["status"] == "success"
    assert response.json["total"] == 10


def test_logs_source_filter(client, monkeypatch):
    monkeypatch.setattr(
        "app.routes.logs.search_logs",
        lambda **kwargs: {
            "total": 5,
            "page": kwargs["page"],
            "per_page": kwargs["per_page"],
            "total_pages": 1,
            "logs": []
        }
    )

    response = client.get("/api/v1/logs?source=csv")

    assert response.status_code == 200


def test_logs_invalid_source(client):
    response = client.get("/api/v1/logs?source=invalid")
    assert response.status_code == 400


def test_logs_invalid_pagination(client):
    response = client.get("/api/v1/logs?page=0")
    assert response.status_code == 400


def test_logs_invalid_date(client):
    response = client.get("/api/v1/logs?start=invalid")
    assert response.status_code == 400


def test_logs_reversed_date_range(client):
    response = client.get(
        "/api/v1/logs"
        "?start=2026-12-10T00:00:00Z"
        "&end=2026-12-01T00:00:00Z"
    )
    assert response.status_code == 400


def test_logs_service_error(client, monkeypatch):
    def fail(**kwargs):
        raise Exception("Elasticsearch unavailable")

    monkeypatch.setattr(
        "app.routes.logs.search_logs", fail
    )

    response = client.get("/api/v1/logs")

    assert response.status_code == 503


# =========================
# ANALYTICS TESTS
# =========================

def test_analytics_success(client, monkeypatch):
    monkeypatch.setattr(
        "app.routes.analytics.get_analytics",
        lambda: {"total_logs": 100}
    )

    response = client.get("/api/v1/analytics/summary")

    assert response.status_code == 200
    assert response.json["analytics"]["total_logs"] == 100


def test_analytics_error(client, monkeypatch):
    def fail():
        raise Exception("Analytics unavailable")

    monkeypatch.setattr(
        "app.routes.analytics.get_analytics", fail
    )

    response = client.get("/api/v1/analytics/summary")

    assert response.status_code == 503


# =========================
# UPLOAD TESTS
# =========================

def test_upload_json_success(client, monkeypatch):
    monkeypatch.setattr(
        "app.routes.upload.process_upload",
        lambda filename, content, extension: {
            "filename": filename,
            "format": extension,
            "total_records": 2,
            "accepted_records": 2,
            "rejected_records": 0
        }
    )

    response = client.post(
        "/api/v1/upload",
        data={
            "file": (
                BytesIO(b'[{"timestamp":"2026-12-03T20:00:00Z"}]'),
                "test.json"
            )
        }
    )

    assert response.status_code == 200
    assert response.json["status"] == "success"
    assert response.json["upload"]["format"] == "json"


def test_upload_csv_success(client, monkeypatch):
    monkeypatch.setattr(
        "app.routes.upload.process_upload",
        lambda *args: {
            "format": "csv",
            "accepted_records": 1
        }
    )

    response = client.post(
        "/api/v1/upload",
        data={
            "file": (
                BytesIO(b"timestamp,level\n2026-12-03,INFO"),
                "test.csv"
            )
        }
    )

    assert response.status_code == 200


def test_upload_missing_file(client):
    response = client.post("/api/v1/upload")
    assert response.status_code == 400


def test_upload_unsupported_format(client):
    response = client.post(
        "/api/v1/upload",
        data={
            "file": (BytesIO(b"test"), "test.txt")
        }
    )

    assert response.status_code == 400


def test_upload_empty_file(client):
    response = client.post(
        "/api/v1/upload",
        data={
            "file": (BytesIO(b""), "empty.json")
        }
    )

    assert response.status_code == 400


def test_upload_processing_error(client, monkeypatch):
    def fail(*args):
        raise ValueError("Invalid JSON")

    monkeypatch.setattr(
        "app.routes.upload.process_upload", fail
    )

    response = client.post(
        "/api/v1/upload",
        data={
            "file": (BytesIO(b"invalid"), "test.json")
        }
    )

    assert response.status_code == 400
    assert response.json["error"] == "Invalid JSON"


def test_upload_internal_error(client, monkeypatch):
    def fail(*args):
        raise Exception("Internal error")

    monkeypatch.setattr(
        "app.routes.upload.process_upload", fail
    )

    response = client.post(
        "/api/v1/upload",
        data={
            "file": (BytesIO(b"{}"), "test.json")
        }
    )

    assert response.status_code == 500


# =========================
# UPLOAD HISTORY TESTS
# =========================

def test_upload_history_success(client, monkeypatch):
    monkeypatch.setattr(
        "app.routes.upload.get_upload_history",
        lambda page, per_page: {
            "total": 2,
            "page": page,
            "per_page": per_page,
            "total_pages": 1,
            "uploads": []
        }
    )

    response = client.get("/api/v1/uploads")

    assert response.status_code == 200
    assert response.json["status"] == "success"
    assert response.json["total"] == 2


def test_upload_history_pagination(client, monkeypatch):
    monkeypatch.setattr(
        "app.routes.upload.get_upload_history",
        lambda page, per_page: {
            "total": 50,
            "page": page,
            "per_page": per_page,
            "total_pages": 5,
            "uploads": []
        }
    )

    response = client.get(
        "/api/v1/uploads?page=2&per_page=10"
    )

    assert response.status_code == 200
    assert response.json["page"] == 2


def test_upload_history_invalid_pagination(client):
    response = client.get("/api/v1/uploads?page=0")
    assert response.status_code == 400


# =========================
# SWAGGER DOCUMENTATION
# =========================

def test_swagger_documentation(client):
    response = client.get("/apispec_1.json")

    assert response.status_code == 200

    paths = response.json["paths"]

    assert "/health" in paths
    assert "/api/v1/logs" in paths
    assert "/api/v1/analytics/summary" in paths
    assert "/api/v1/upload" in paths
    assert "/api/v1/uploads" in paths
    assert "/api/v1/search-history" in paths


# =========================
# UPLOAD SERVICE VALIDATION
# =========================

def test_jsonl_valid_records():
    from app.services.upload_service import parse_file

    content = (
        b'{"timestamp":"2026-12-03T20:00:00Z"}\n'
        b'{"timestamp":"2026-12-03T21:00:00Z"}\n'
    )

    records = parse_file(content, "jsonl")
    assert len(records) == 2


def test_jsonl_malformed_record():
    from app.services.upload_service import parse_file

    records = parse_file(
        b'{"timestamp":"2026-12-03T20:00:00Z"}\ninvalid-json\n',
        "jsonl"
    )

    assert len(records) == 2
    assert records[1]["_invalid_record"] is True


def test_missing_timestamp():
    from app.services.upload_service import validate_record

    valid, error = validate_record({"level": "INFO"})

    assert valid is False
    assert error == "Missing timestamp"


def test_invalid_timestamp():
    from app.services.upload_service import validate_record

    valid, error = validate_record({"timestamp": "invalid"})

    assert valid is False
    assert error == "Invalid timestamp"


def test_non_object_record():
    from app.services.upload_service import validate_record

    valid, error = validate_record(["invalid"])

    assert valid is False
    assert error == "Record must be a JSON object"


def test_csv_missing_columns():
    from app.services.upload_service import parse_file

    import pytest

    with pytest.raises(ValueError, match="Missing CSV columns"):
        parse_file(b"timestamp,level\n2026-12-03,INFO", "csv")


def test_upload_exceeds_size_limit():
    from app.services.upload_service import process_upload
    from app.services import upload_service

    import pytest

    with pytest.raises(ValueError, match="5 MB limit"):
        process_upload(
            "large.json",
            b"x" * (upload_service.MAX_FILE_SIZE + 1),
            "json"
        )


def test_upload_empty_json_array():
    from app.services.upload_service import process_upload

    import pytest

    with pytest.raises(ValueError, match="no records"):
        process_upload("empty.json", b"[]", "json")


def test_upload_logstash_failure(monkeypatch):
    from app.services import upload_service
    import requests

    class FakeCollection:
        def insert_one(self, document):
            self.document = document

    class FakeClient:
        def close(self):
            pass

    collection = FakeCollection()

    monkeypatch.setattr(
        upload_service,
        "get_mongodb_collection",
        lambda: (FakeClient(), collection)
    )

    def fail(*args, **kwargs):
        raise requests.Timeout("Logstash timeout")

    monkeypatch.setattr(upload_service.requests, "post", fail)

    result = upload_service.process_upload(
        "test.json",
        b'{"timestamp":"2026-12-03T20:00:00Z"}',
        "json"
    )

    assert result["accepted_records"] == 0
    assert result["rejected_records"] == 1
    assert result["errors"][0]["error"] == "Logstash ingestion failed"
    assert result["status"] == "rejected"
    assert collection.document["status"] == "rejected"
    assert collection.document["size_bytes"] == result["size_bytes"]


def test_jsonl_mixed_valid_and_invalid(monkeypatch):
    from app.services import upload_service

    class FakeCollection:
        def insert_one(self, document):
            self.document = document

    class FakeClient:
        def close(self):
            pass

    class FakeResponse:
        def raise_for_status(self):
            pass

    collection = FakeCollection()

    monkeypatch.setattr(
        upload_service,
        "get_mongodb_collection",
        lambda: (FakeClient(), collection)
    )

    monkeypatch.setattr(
        upload_service.requests,
        "post",
        lambda *args, **kwargs: FakeResponse()
    )

    content = (
        b'{"timestamp":"2026-12-03T20:00:00Z"}\n'
        b'invalid-json\n'
    )

    result = upload_service.process_upload(
        "mixed.jsonl", content, "jsonl"
    )

    assert result["total_records"] == 2
    assert result["accepted_records"] == 1
    assert result["rejected_records"] == 1
    assert result["status"] == "partial"
    assert result["size_bytes"] == len(content)
    assert collection.document["status"] == "partial"
    assert collection.document["size_bytes"] == len(content)
