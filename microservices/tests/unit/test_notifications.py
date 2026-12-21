"""Testy jednostkowe serwisu powiadomień – wybór szablonu wiadomości."""
import logging

from notifications import main as notifications


def test_order_created_sends_email(caplog):
    with caplog.at_level(logging.INFO, logger="notifications"):
        notifications.handle({"event": "order_created", "order_id": 5, "customer": "Jan",
                              "email": "jan@example.com", "amount": 10.0})
    assert "[EMAIL] do: jan@example.com" in caplog.text
    assert "Zamówienie #5 przyjęte" in caplog.text


def test_paid_status_sends_email_and_sms(caplog):
    with caplog.at_level(logging.INFO, logger="notifications"):
        notifications.handle({"event": "order_status_changed", "status": "paid", "order_id": 5,
                              "email": "jan@example.com", "amount": 10.0})
    assert "[EMAIL+SMS]" in caplog.text


def test_unknown_status_is_skipped(caplog):
    with caplog.at_level(logging.INFO, logger="notifications"):
        notifications.handle({"event": "order_status_changed", "status": "shipped", "order_id": 5})
    assert "brak szablonu" in caplog.text
