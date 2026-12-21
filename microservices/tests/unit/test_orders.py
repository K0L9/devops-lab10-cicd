"""Testy jednostkowe serwisu zamówień – logika endpointów, cache-aside, zdarzenia."""
import json

import psycopg
import pytest

from conftest import FakeDb, FakeRedis, order_row
from orders import main as orders


@pytest.fixture
def fake_cache(monkeypatch):
    cache = FakeRedis()
    monkeypatch.setattr(orders, "cache", cache)
    return cache


@pytest.fixture
def client():
    return orders.app.test_client()


def test_create_order_requires_fields(client, fake_cache):
    resp = client.post("/orders", json={"customer": "Jan"})
    assert resp.status_code == 400


def test_create_order_saves_to_cache_and_publishes_event(client, fake_cache, events, monkeypatch):
    monkeypatch.setattr(orders, "db", FakeDb(order_row(order_id=7)))
    resp = client.post("/orders", json={"customer": "Jan Test", "email": "jan@example.com",
                                        "product": "Klawiatura", "amount": 149.99})
    assert resp.status_code == 201
    assert fake_cache.exists("order:7") and fake_cache.ttl("order:7") == orders.CACHE_TTL
    assert events[0]["event"] == "order_created" and events[0]["order_id"] == 7


def test_get_order_cache_hit(client, fake_cache):
    fake_cache.set("order:3", json.dumps({"id": 3, "status": "new"}), ex=300)
    resp = client.get("/orders/3")
    assert resp.headers["X-Cache"] == "HIT"
    assert resp.get_json()["source"] == "cache"


def test_get_order_cache_miss_reads_database(client, fake_cache, monkeypatch):
    monkeypatch.setattr(orders, "db", FakeDb(order_row(order_id=4)))
    resp = client.get("/orders/4")
    assert resp.headers["X-Cache"] == "MISS"
    assert resp.get_json()["source"] == "database"
    assert fake_cache.exists("order:4")             # po MISS zapis do cache


def test_get_missing_order_404(client, fake_cache, monkeypatch):
    monkeypatch.setattr(orders, "db", FakeDb(None))
    assert client.get("/orders/999").status_code == 404


def test_change_status_validates_and_invalidates_cache(client, fake_cache, events, monkeypatch):
    assert client.patch("/orders/1/status", json={"status": "zly"}).status_code == 400
    fake_cache.set("order:1", "{}", ex=300)
    monkeypatch.setattr(orders, "db", FakeDb(order_row(order_id=1, status="paid")))
    resp = client.patch("/orders/1/status", json={"status": "paid"})
    assert resp.status_code == 200
    assert not fake_cache.exists("order:1")          # cache unieważniony
    assert events[-1]["event"] == "order_status_changed"


def test_health_degraded_when_database_down(client, fake_cache, monkeypatch):
    def broken_db():
        raise psycopg.OperationalError("brak bazy")
    monkeypatch.setattr(orders, "db", broken_db)
    resp = client.get("/health")
    assert resp.status_code == 503
    body = resp.get_json()
    assert body["postgres"] == "down" and body["redis"] == "ok"
    assert body["service"] == "orders" and "version" in body


def test_version_and_metrics_endpoints(client, monkeypatch):
    monkeypatch.setenv("APP_VERSION", "9.9.9")
    assert client.get("/version").get_json()["version"] == "9.9.9"
    metrics = client.get("/metrics").get_data(as_text=True)
    assert "ms_requests_total" in metrics and "ms_info" in metrics
