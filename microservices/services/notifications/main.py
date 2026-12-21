"""
Serwis powiadomień (notifications) – konsument kolejki RabbitMQ `order_events`.

Po odebraniu zdarzenia "wysyła" e-mail/SMS – w ramach symulacji tylko loguje komunikat.
Potwierdzenie (ack) wysyłamy dopiero po obsłużeniu wiadomości: jeśli serwis padnie w trakcie,
RabbitMQ dostarczy wiadomość ponownie.
"""
import json

from common import rabbit
from common.config import retry, setup_logging

SERVICE = "notifications"
log = setup_logging(SERVICE)

TEMPLATES = {
    "order_created": ("EMAIL", "Zamówienie #{order_id} przyjęte",
                      "Dzień dobry {customer}, przyjęliśmy zamówienie na kwotę {amount:.2f} zł."),
    "paid": ("EMAIL+SMS", "Zamówienie #{order_id} opłacone",
             "Płatność {amount:.2f} zł zaksięgowana. Przygotowujemy wysyłkę."),
    "payment_failed": ("EMAIL", "Problem z płatnością #{order_id}",
                       "Płatność nie powiodła się – spróbuj ponownie."),
}


def handle(event: dict) -> None:
    key = event["event"] if event["event"] == "order_created" else event.get("status")
    if key not in TEMPLATES:
        log.info("Zdarzenie %s/%s – brak szablonu, pomijam", event["event"], event.get("status"))
        return
    channel, subject, body = TEMPLATES[key]
    log.info("[%s] do: %s | temat: %s | %s", channel, event["email"],
             subject.format(**event), body.format(**event))


def on_message(ch, method, properties, body):
    event = json.loads(body)
    log.info("Odebrano z kolejki %s: %s (zamówienie #%s)",
             method.routing_key, event.get("event"), event.get("order_id"))
    handle(event)
    ch.basic_ack(delivery_tag=method.delivery_tag)


def consume():
    conn = rabbit.connect()
    ch = conn.channel()
    rabbit.declare_queue(ch)
    ch.basic_qos(prefetch_count=1)          # jedna nieobsłużona wiadomość naraz
    ch.basic_consume(queue=rabbit.queue_name(), on_message_callback=on_message)
    log.info("Nasłuchuję kolejki '%s'...", rabbit.queue_name())
    ch.start_consuming()


if __name__ == "__main__":
    while True:                              # po zerwaniu połączenia łączymy się ponownie
        retry(consume, "RabbitMQ")
