"""
Serwis płatności (payments) – port 8000 w kontenerze (z zewnątrz przez bramkę /api/payments/)

  POST /payments          – {"order_id": 1, "amount": 99.99, "method": "card"}
                            1. pobiera zamówienie z serwisu zamówień (REST),
                            2. weryfikuje płatność (symulacja bramki: kwota musi się zgadzać),
                            3. zapisuje transakcję w swojej bazie (payments),
                            4. zmienia status zamówienia w serwisie zamówień (paid / payment_failed)
                               -> orders wysyła zdarzenie do RabbitMQ -> powiadomienie klienta.
  GET  /payments/<id>
  GET  /health, /version, /metrics
"""
import psycopg
import requests
from flask import Flask, jsonify, request
from waitress import serve

from common.config import clean, env, pg_conninfo, retry, setup_logging
from common.metrics import instrument, version_info

SERVICE = "payments"
log = setup_logging(SERVICE)
app = Flask(__name__)
instrument(app, SERVICE)                                # /metrics, /version
ORDERS_URL = env("ORDERS_URL", "http://orders:8000")
METHODS = {"card", "blik", "transfer"}


def db():
    return psycopg.connect(pg_conninfo("PAYMENTS_DB"))     # osobna baza danych serwisu płatności


def init_db():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS payments (
                id          SERIAL PRIMARY KEY,
                order_id    INTEGER NOT NULL,
                amount      NUMERIC(10,2) NOT NULL,
                method      TEXT NOT NULL,
                status      TEXT NOT NULL,
                created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
            )""")
    log.info("Baza płatności gotowa")


def to_dict(row) -> dict:
    return {"id": row[0], "order_id": row[1], "amount": float(row[2]), "method": row[3],
            "status": row[4], "created_at": row[5].isoformat()}


@app.post("/payments")
def create_payment():
    data = request.get_json(silent=True) or {}
    try:
        order_id, amount = int(data["order_id"]), round(float(data["amount"]), 2)
    except (KeyError, ValueError, TypeError):
        return jsonify({"error": "wymagane pola: order_id, amount"}), 400
    method = data.get("method", "card")
    if method not in METHODS:
        return jsonify({"error": f"metoda płatności: {sorted(METHODS)}"}), 400

    # 1. zamówienie z serwisu zamówień (komunikacja synchroniczna REST)
    resp = requests.get(f"{ORDERS_URL}/orders/{order_id}", timeout=5)
    if resp.status_code == 404:
        return jsonify({"error": "nie ma takiego zamówienia"}), 404
    order = resp.json()
    if order["status"] == "paid":
        return jsonify({"error": "zamówienie jest już opłacone"}), 409

    # 2. symulacja bramki płatniczej
    status = "completed" if abs(amount - order["amount"]) < 0.01 else "failed"

    # 3. zapis transakcji
    with db() as conn:
        row = conn.execute(
            "INSERT INTO payments (order_id, amount, method, status) VALUES (%s,%s,%s,%s) "
            "RETURNING id, order_id, amount, method, status, created_at",
            (order_id, amount, method, status)).fetchone()
    payment = to_dict(row)
    log.info("Płatność #%d za zamówienie #%d: %s (%.2f zł, %s)",
             payment["id"], order_id, status.upper(), amount, clean(method))

    # 4. aktualizacja statusu zamówienia
    new_status = "paid" if status == "completed" else "payment_failed"
    requests.patch(f"{ORDERS_URL}/orders/{order_id}/status", json={"status": new_status}, timeout=5)
    return jsonify(payment), 201


@app.get("/payments/<int:payment_id>")
def get_payment(payment_id: int):
    with db() as conn:
        row = conn.execute("SELECT id, order_id, amount, method, status, created_at FROM payments "
                           "WHERE id = %s", (payment_id,)).fetchone()
    if row is None:
        return jsonify({"error": "nie ma takiej płatności"}), 404
    return jsonify(to_dict(row))


@app.get("/health")
def health():
    try:
        with db() as conn:
            conn.execute("SELECT 1")
        return jsonify({"status": "ok", "postgres": "ok", **version_info(SERVICE)})
    except psycopg.Error:
        return jsonify({"status": "degraded", "postgres": "down", **version_info(SERVICE)}), 503


if __name__ == "__main__":
    retry(init_db, "PostgreSQL")
    # 0.0.0.0 – patrz komentarz w orders/main.py (nasłuch w sieci Dockera, bez portu na hoście)
    serve(app, host="0.0.0.0", port=8000, threads=8)  # nosec B104
