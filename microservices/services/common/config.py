"""Wspólne narzędzia dla wszystkich mikroserwisów: konfiguracja z env, logowanie, ponawianie prób."""
import logging
import os
import sys
import time


def env(name: str, default: str | None = None) -> str:
    value = os.getenv(name, default)
    if value is None:
        raise RuntimeError(f"Brak wymaganej zmiennej środowiskowej {name}")
    return value


def setup_logging(service: str) -> logging.Logger:
    """Logi na stdout w jednym formacie – łatwe do odczytu przez `docker compose logs`."""
    logging.basicConfig(
        level=logging.INFO,
        format=f"%(asctime)s %(levelname)-7s [{service}] %(message)s",
        datefmt="%H:%M:%S",
        stream=sys.stdout,
        force=True,
    )
    logging.getLogger("pika").setLevel(logging.WARNING)
    logging.getLogger("waitress").setLevel(logging.WARNING)
    return logging.getLogger(service)


def retry(fn, what: str, attempts: int = 30, delay: float = 2.0):
    """Wywołuje fn() aż do skutku – brokery (Kafka, RabbitMQ) startują dłużej niż serwisy."""
    log = logging.getLogger("retry")
    for i in range(1, attempts + 1):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 – celowo łapiemy wszystko i ponawiamy
            log.warning("%s niedostępny (próba %d/%d): %s", what, i, attempts, exc)
            time.sleep(delay)
    raise RuntimeError(f"{what} niedostępny po {attempts} próbach")


def clean(value) -> str:
    """Tekst od użytkownika do logów: zamiana znaków nowej linii, żeby nie dało się
    dopisać fałszywych wpisów do logu (CodeQL py/log-injection, CWE-117)."""
    return str(value).replace("\r", "\\r").replace("\n", "\\n")


def pg_conninfo(dbname_env: str) -> str:
    return (
        f"host={env('DB_HOST', 'postgres')} port={env('DB_PORT', '5432')} "
        f"dbname={env(dbname_env)} user={env('POSTGRES_USER')} "
        f"password={env('POSTGRES_PASSWORD')} connect_timeout=3"
    )
