"""
Serwis zamówień (orders) – port 8000 w kontenerze (z zewnątrz przez bramkę /api/orders/)

  POST  /orders               – nowe zamówienie: zapis w PostgreSQL + zapis w cache Redis (TTL)
                                + zdarzenie do RabbitMQ (order_events)
  GET   /orders/<id>          – status zamówienia: najpierw Redis (HIT), jeśli brak -> baza (MISS) i zapis do Redis
  PATCH /orders/<id>/status   – zmiana statusu (wywołuje serwis płatności): baza + unieważnienie cache
                                + zdarzenie do RabbitMQ (powiadomienie klienta)
  GET   /health, /version, /metrics

Lab10: wersja z Lab3 bez Kafki/analityki (tu ważny jest pipeline CI/CD, nie broker).
"""
import json
from datetime import datetime, timezone

import psycopg
import redis
from flask import Flask, jsonify, request
from waitress import serve

from common import rabbit
from common.config import clean, env, pg_conninfo, retry, setup_logging
from common.metrics import instrument, version_info

SERVICE = "orders"
log = setup_logging(SERVICE)
app = Flask(__name__)
instrument(app, SERVICE)                                # /metrics, /version

CACHE_TTL = int(env("CACHE_TTL_SECONDS", "300"))          # 5 minut
cache = redis.Redis(host=env("REDIS_HOST", "redis"), port=int(env("REDIS_PORT", "6379")),
                    decode_responses=True)
STATUSES = {"new", "paid", "payment_failed", "shipped", "cancelled"}


def db():
    return psycopg.connect(pg_conninfo("ORDERS_DB"))       # baza danych serwisu zamówień


def init_db():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id          SERIAL PRIMARY KEY,
                customer    TEXT NOT NULL,
                email       TEXT NOT NULL,
                product     TEXT NOT NULL,
                quantity    INTEGER NOT NULL CHECK (quantity > 0),
                amount      NUMERIC(10,2) NOT NULL CHECK (amount > 0),
                status      TEXT NOT NULL DEFAULT 'new',
                created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
                updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
            )""")
    log.info("Baza zamówień gotowa")


# Zapytania SQL jako stałe teksty – bez f-stringów (Bandit B608). Wartości zawsze przez parametry %s.
SQL_INSERT = ("INSERT INTO orders (customer, email, product, quantity, amount) VALUES (%s,%s,%s,%s,%s) "
              "RETURNING id, customer, email, product, quantity, amount, status, created_at, updated_at")
SQL_SELECT = ("SELECT id, customer, email, product, quantity, amount, status, created_at, updated_at "
              "FROM orders WHERE id = %s")
SQL_UPDATE_STATUS = ("UPDATE orders SET status = %s, updated_at = now() WHERE id = %s "
                     "RETURNING id, customer, email, product, quantity, amount, status, created_at, updated_at")


def row_to_dict(row) -> dict:
    return {"id": row[0], "customer": row[1], "email": row[2], "product": row[3],
            "quantity": row[4], "amount": float(row[5]), "status": row[6],
            "created_at": row[7].isoformat(), "updated_at": row[8].isoformat()}


def cache_key(order_id: int) -> str:
    return f"order:{order_id}"


def cache_store(order: dict) -> None:
    # SET z EX = TTL: Redis sam usunie klucz po CACHE_TTL sekundach
    cache.set(cache_key(order["id"]), json.dumps(order), ex=CACHE_TTL)


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


@app.post("/orders")
def create_order():
    data = request.get_json(silent=True) or {}
    try:
        customer, email, product = (str(data[k]).strip() for k in ("customer", "email", "product"))
        quantity, amount = int(data.get("quantity", 1)), round(float(data["amount"]), 2)
    except (KeyError, ValueError, TypeError):
        return jsonify({"error": "wymagane pola: customer, email, product, amount (quantity opcjonalnie)"}), 400

    with db() as conn:
        row = conn.execute(SQL_INSERT, (customer, email, product, quantity, amount)).fetchone()
    order = row_to_dict(row)
    cache_store(order)
    log.info("Nowe zamówienie #%d (%s, %.2f zł) – zapisane w bazie i w cache (TTL %ds)",
             order["id"], clean(product), amount, CACHE_TTL)

    event = {"event": "order_created", "order_id": order["id"], "customer": customer,
             "email": email, "product": product, "amount": amount, "timestamp": now()}
    rabbit.publish(event)                       # -> serwis powiadomień
    return jsonify(order), 201


@app.get("/orders/<int:order_id>")
def get_order(order_id: int):
    cached = cache.get(cache_key(order_id))
    if cached is not None:
        ttl = cache.ttl(cache_key(order_id))
        log.info("Zamówienie #%d: cache HIT (TTL pozostało %ds)", order_id, ttl)
        body = {**json.loads(cached), "source": "cache", "cache_ttl": ttl}
        return jsonify(body), 200, {"X-Cache": "HIT"}

    with db() as conn:
        row = conn.execute(SQL_SELECT, (order_id,)).fetchone()
    if row is None:
        return jsonify({"error": "nie ma takiego zamówienia"}), 404
    order = row_to_dict(row)
    cache_store(order)
    log.info("Zamówienie #%d: cache MISS -> odczyt z bazy, zapis do Redis (TTL %ds)", order_id, CACHE_TTL)
    return jsonify({**order, "source": "database", "cache_ttl": CACHE_TTL}), 200, {"X-Cache": "MISS"}


@app.patch("/orders/<int:order_id>/status")
def change_status(order_id: int):
    status = (request.get_json(silent=True) or {}).get("status")
    if status not in STATUSES:
        return jsonify({"error": f"status musi być jednym z: {sorted(STATUSES)}"}), 400
    with db() as conn:
        row = conn.execute(SQL_UPDATE_STATUS, (status, order_id)).fetchone()
    if row is None:
        return jsonify({"error": "nie ma takiego zamówienia"}), 404
    order = row_to_dict(row)
    cache.delete(cache_key(order_id))           # unieważnienie cache – następny odczyt pobierze świeże dane
    log.info("Zamówienie #%d: status -> %s (cache unieważniony)", order_id, clean(status))
    rabbit.publish({"event": "order_status_changed", "order_id": order_id, "status": status,
                    "customer": order["customer"], "email": order["email"],
                    "amount": order["amount"], "timestamp": now()})
    return jsonify(order)


@app.get("/health")
def health():
    checks = {}
    try:
        with db() as conn:
            conn.execute("SELECT 1")
        checks["postgres"] = "ok"
    except psycopg.Error:
        checks["postgres"] = "down"
    try:
        cache.ping()
        checks["redis"] = "ok"
    except redis.RedisError:
        checks["redis"] = "down"
    ok = all(v == "ok" for v in checks.values())
    body = {"status": "ok" if ok else "degraded", **checks, **version_info(SERVICE)}
    return jsonify(body), (200 if ok else 503)


if __name__ == "__main__":
    retry(init_db, "PostgreSQL")
    retry(cache.ping, "Redis")
    # 0.0.0.0 jest konieczne w kontenerze (ruch przychodzi z sieci Dockera); port nie jest
    # publikowany na hoście – dostęp tylko przez bramkę nginx.
    serve(app, host="0.0.0.0", port=8000, threads=8)  # nosec B104
