"""
Testy integracyjne CAŁEGO systemu – przez bramkę nginx (obraz "web"), tak jak użytkownik.

Uruchamiane:
  - w pipeline (job integration-tests) na tymczasowym środowisku z obrazami pobranymi z GHCR,
  - po wdrożeniu na TEST/PROD jako smoke-test (scripts/deploy.ps1 -> BASE_URL środowiska).

Zmienne:  BASE_URL (np. http://localhost:8110),
          EXPECTED_MONOLITH / EXPECTED_MICROSERVICES / EXPECTED_WEB – oczekiwane wersje (opcjonalne).
"""
import os
import time
import uuid

import pytest
import requests

BASE = os.getenv("BASE_URL", "http://localhost:8130").rstrip("/")


def get(path, **kw):
    return requests.get(f"{BASE}{path}", timeout=10, **kw)


def post(path, body):
    return requests.post(f"{BASE}{path}", json=body, timeout=10)


# ---------------------------------------------------------------- web (frontend + bramka)
def test_web_serves_frontend_with_security_headers():
    resp = get("/")
    assert resp.status_code == 200
    assert "Lab10 – panel DevOps" in resp.text
    assert "default-src 'self'" in resp.headers["Content-Security-Policy"]
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert get("/manifest.webmanifest").json()["short_name"] == "Lab10"     # PWA


def test_metrics_not_exposed_through_gateway():
    assert get("/api/monolith/metrics").status_code == 404
    assert get("/api/orders/metrics").status_code == 404


# ---------------------------------------------------------------- monolit
def test_monolith_health_and_database():
    body = get("/api/monolith/health").json()
    assert body["status"] == "ok" and body["database"] == "connected"


def test_monolith_note_roundtrip():
    text = f"integracja-{uuid.uuid4()}"
    created = post("/api/monolith/api/notes", {"text": text})
    assert created.status_code == 201
    notes = get("/api/monolith/api/notes").json()
    assert any(n["id"] == created.json()["id"] and n["text"] == text for n in notes)


# ---------------------------------------------------------------- mikroserwisy
@pytest.mark.parametrize("service", ["orders", "payments"])
def test_microservice_health(service):
    resp = get(f"/api/{service}/health")
    assert resp.status_code == 200 and resp.json()["status"] == "ok"


def test_order_cache_miss_then_hit():
    order = post("/api/orders/orders", {"customer": "Jan Test", "email": "jan@example.com",
                                        "product": "Mysz", "amount": 25.5}).json()
    # zamówienie trafiło do cache przy zapisie -> pierwszy odczyt to HIT
    assert get(f"/api/orders/orders/{order['id']}").headers["X-Cache"] == "HIT"


def test_full_payment_flow_across_services():
    """orders -> payments (REST) -> orders: status paid, cache unieważniony (MISS)."""
    order = post("/api/orders/orders", {"customer": "Jan Test", "email": "jan@example.com",
                                        "product": "Monitor", "amount": 899.0}).json()
    pay = post("/api/payments/payments", {"order_id": order["id"], "amount": 899.0, "method": "card"})
    assert pay.status_code == 201 and pay.json()["status"] == "completed"
    resp = get(f"/api/orders/orders/{order['id']}")
    assert resp.json()["status"] == "paid"
    assert resp.headers["X-Cache"] == "MISS"


# ---------------------------------------------------------------- wersje (czy działa to, co wdrożono)
@pytest.mark.parametrize("path, var", [
    ("/api/monolith/version", "EXPECTED_MONOLITH"),
    ("/api/orders/version", "EXPECTED_MICROSERVICES"),
    ("/api/payments/version", "EXPECTED_MICROSERVICES"),
    ("/version.json", "EXPECTED_WEB"),
])
def test_deployed_versions(path, var):
    expected = os.getenv(var)
    if not expected:
        pytest.skip(f"brak {var}")
    # krótkie ponawianie – nginx może jeszcze trzymać stary adres kontenera w DNS cache (10 s)
    for _ in range(10):
        if get(path).json()["version"] == expected:
            return
        time.sleep(1.5)
    assert get(path).json()["version"] == expected
