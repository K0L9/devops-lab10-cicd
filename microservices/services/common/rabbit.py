"""RabbitMQ (biblioteka pika) – publikowanie zdarzeń do kolejki order_events."""
import json
import logging

import pika

from .config import env

log = logging.getLogger("rabbit")


def queue_name() -> str:
    return env("RABBITMQ_QUEUE", "order_events")


def connect() -> pika.BlockingConnection:
    params = pika.ConnectionParameters(
        host=env("RABBITMQ_HOST", "rabbitmq"),
        port=int(env("RABBITMQ_PORT", "5672")),
        credentials=pika.PlainCredentials(env("RABBITMQ_DEFAULT_USER"), env("RABBITMQ_DEFAULT_PASS")),
        heartbeat=30,
    )
    return pika.BlockingConnection(params)


def declare_queue(channel) -> None:
    # durable=True: kolejka przetrwa restart brokera (razem z wiadomościami persistent)
    channel.queue_declare(queue=queue_name(), durable=True)


def publish(event: dict) -> None:
    """Wysyła zdarzenie JSON do kolejki. Nowe połączenie na każde zdarzenie – proste i bezpieczne
    przy wielu wątkach serwera HTTP (BlockingConnection nie jest thread-safe)."""
    with connect() as conn:
        ch = conn.channel()
        declare_queue(ch)
        ch.basic_publish(
            exchange="",                       # domyślny exchange -> routing po nazwie kolejki
            routing_key=queue_name(),
            body=json.dumps(event, ensure_ascii=False).encode(),
            properties=pika.BasicProperties(
                content_type="application/json",
                delivery_mode=pika.DeliveryMode.Persistent,   # wiadomość zapisywana na dysk
            ),
        )
    log.info("RabbitMQ -> %s: %s", queue_name(), event.get("event"))
