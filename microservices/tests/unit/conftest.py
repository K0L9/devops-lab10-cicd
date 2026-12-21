"""
Atrapy (fakes) infrastruktury dla testów jednostkowych mikroserwisów.

Testy jednostkowe nie potrzebują PostgreSQL, Redisa ani RabbitMQ – podmieniamy:
  - cache Redis -> FakeRedis (słownik w pamięci),
  - połączenie z bazą -> FakeDb (zwraca przygotowany wiersz),
  - publikację do RabbitMQ -> lista opublikowanych zdarzeń.
Prawdziwą współpracę z infrastrukturą sprawdzają testy integracyjne (tests/integration).
"""
from datetime import datetime, timezone

import pytest


class FakeRedis:
    def __init__(self):
        self.data, self.ttls = {}, {}

    def get(self, key):
        return self.data.get(key)

    def set(self, key, value, ex=None):
        self.data[key], self.ttls[key] = value, ex

    def ttl(self, key):
        return self.ttls.get(key, -2)

    def delete(self, key):
        self.data.pop(key, None)

    def exists(self, key):
        return key in self.data

    def ping(self):
        return True


class FakeDb:
    """Udaje `with psycopg.connect() as conn: conn.execute(...).fetchone()`."""

    def __init__(self, row=None):
        self.row, self.queries = row, []

    def __call__(self):            # db() w serwisie zwraca połączenie
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        self.queries.append((sql, params))
        return self

    def fetchone(self):
        return self.row


NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)


def order_row(order_id=1, amount=149.99, status="new"):
    # kolejność kolumn jak w orders.main.COLUMNS
    return (order_id, "Jan Test", "jan@example.com", "Klawiatura", 1, amount, status, NOW, NOW)


@pytest.fixture
def events(monkeypatch):
    """Zamiast RabbitMQ – lista zdarzeń, które serwis próbował opublikować."""
    from common import rabbit
    published = []
    monkeypatch.setattr(rabbit, "publish", published.append)
    return published
