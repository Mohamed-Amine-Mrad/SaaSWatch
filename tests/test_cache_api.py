from unittest.mock import Mock

import pytest

from app import create_app


@pytest.fixture
def client(monkeypatch):
    app = create_app()
    app.config["TESTING"] = True

    monkeypatch.setattr(
        "app.routes.logs.save_search_history",
        Mock()
    )

    return app.test_client()


def test_api_cache_miss(client, monkeypatch):
    result = {"total": 1, "logs": []}

    search = Mock(return_value=result)
    store = Mock(return_value=True)

    monkeypatch.setattr(
        "app.routes.logs.get_cached_result",
        Mock(return_value=None)
    )
    monkeypatch.setattr(
        "app.routes.logs.search_logs", search
    )
    monkeypatch.setattr(
        "app.routes.logs.cache_result", store
    )

    response = client.get("/api/v1/logs")

    assert response.status_code == 200
    assert response.headers["X-Cache"] == "MISS"

    search.assert_called_once()
    store.assert_called_once()


def test_api_cache_hit(client, monkeypatch):
    result = {"total": 1, "logs": []}

    search = Mock()
    history = Mock()

    monkeypatch.setattr(
        "app.routes.logs.get_cached_result",
        Mock(return_value=result)
    )
    monkeypatch.setattr(
        "app.routes.logs.search_logs", search
    )
    monkeypatch.setattr(
        "app.routes.logs.save_search_history", history
    )

    response = client.get("/api/v1/logs")

    assert response.status_code == 200
    assert response.headers["X-Cache"] == "HIT"

    search.assert_not_called()
    history.assert_called_once()


def test_api_cache_write_failure(client, monkeypatch):
    monkeypatch.setattr(
        "app.routes.logs.get_cached_result",
        Mock(return_value=None)
    )
    monkeypatch.setattr(
        "app.routes.logs.search_logs",
        Mock(return_value={"total": 0, "logs": []})
    )
    monkeypatch.setattr(
        "app.routes.logs.cache_result",
        Mock(return_value=False)
    )

    response = client.get("/api/v1/logs")

    assert response.status_code == 200
    assert response.headers["X-Cache"] == "MISS"


@pytest.mark.parametrize("per_page", [0, 51, 100])
def test_search_pagination_limit(client, per_page):
    response = client.get(
        f"/api/v1/logs?per_page={per_page}"
    )

    assert response.status_code == 400
