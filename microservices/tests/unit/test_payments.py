"""Testy jednostkowe serwisu płatności – walidacja i symulacja bramki płatniczej."""
import pytest

from conftest import NOW, FakeDb
from payments import main as payments


class FakeResponse:
    def __init__(self, status_code, body=None):
        self.status_code, self._body = status_code, body

    def json(self):
        return self._body


@pytest.fixture
def client():
    return payments.app.test_client()


@pytest.fixture
def orders_api(monkeypatch):
    """Podmienia wywołania REST do serwisu zamówień; zapisuje zmiany statusu."""
    calls = {"patched": []}

    def fake_get(url, timeout):
        if url.endswith("/orders/404"):
            return FakeResponse(404, {"error": "brak"})
        return FakeResponse(200, {"id": 1, "amount": 59.90, "status": "new", "customer": "Jan"})

    def fake_patch(url, json, timeout):
        calls["patched"].append(json["status"])
        return FakeResponse(200, {})

    monkeypatch.setattr(payments.requests, "get", fake_get)
    monkeypatch.setattr(payments.requests, "patch", fake_patch)
    return calls


def test_payment_requires_fields(client):
    assert client.post("/payments", json={"amount": 10}).status_code == 400


def test_payment_rejects_unknown_method(client):
    resp = client.post("/payments", json={"order_id": 1, "amount": 10, "method": "bitcoin"})
    assert resp.status_code == 400


def test_payment_for_missing_order_404(client, orders_api):
    assert client.post("/payments", json={"order_id": 404, "amount": 10}).status_code == 404


@pytest.mark.parametrize("amount, status, order_status", [
    (59.90, "completed", "paid"),              # kwota się zgadza
    (1.00, "failed", "payment_failed"),        # zła kwota -> odrzucona
])
def test_payment_result_updates_order(client, orders_api, monkeypatch, amount, status, order_status):
    monkeypatch.setattr(payments, "db", FakeDb((1, 1, amount, "blik", status, NOW)))
    resp = client.post("/payments", json={"order_id": 1, "amount": amount, "method": "blik"})
    assert resp.status_code == 201
    assert resp.get_json()["status"] == status
    assert orders_api["patched"] == [order_status]
