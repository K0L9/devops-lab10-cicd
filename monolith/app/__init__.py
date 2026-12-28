"""
Prosta aplikacja Flask (REST API) – wspólna aplikacja dla laboratoriów DevOps.

Fabryka aplikacji `create_app()` tworzy obiekt Flask, konfiguruje logowanie,
rejestruje endpointy i (poza trybem testów jednostkowych) zakłada tabelę w bazie.
"""
import logging
import os
import time

from flask import Flask, g, request

from . import db
from .routes import APP_INFO, REQUEST_COUNT, bp


def configure_logging(app_env: str) -> None:
    """Logi idą na stdout – Docker zbiera je i pokazuje w `docker logs`."""
    level = logging.DEBUG if app_env == "development" else logging.INFO
    logging.basicConfig(
        level=level,
        format=f"%(asctime)s %(levelname)s [{app_env}] %(name)s: %(message)s",
        force=True,
    )


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config["APP_ENV"] = os.getenv("APP_ENV", "development")
    app.config["APP_VERSION"] = os.getenv("APP_VERSION", "1.0.0")
    # Kolor wdrożenia (blue/green) – ustawiany przez skrypt deploy; "none" poza blue-green
    app.config["APP_COLOR"] = os.getenv("APP_COLOR", "none")
    # Commit, z którego zbudowano obraz – wiadomo dokładnie, jaki kod działa na środowisku
    app.config["GIT_SHA"] = os.getenv("GIT_SHA", "local")[:7]
    app.config["TESTING"] = False
    if config:
        app.config.update(config)

    configure_logging(app.config["APP_ENV"])
    log = logging.getLogger("app")

    app.register_blueprint(bp)
    APP_INFO.labels(app.config["APP_VERSION"], app.config["APP_ENV"]).set(1)

    # --- prosty log każdego żądania (metoda, ścieżka, kod, czas) ---
    @app.before_request
    def _start_timer():
        g.start = time.perf_counter()

    @app.after_request
    def _log_request(response):
        ms = (time.perf_counter() - g.get("start", time.perf_counter())) * 1000
        # etykieta = szablon trasy (np. /api/notes), nie surowa ścieżka – inaczej każdy
        # losowy URL tworzyłby nową serię w Prometheusie
        route = request.url_rule.rule if request.url_rule else "other"
        REQUEST_COUNT.labels(request.method, route, response.status_code).inc()
        if route != "/metrics":
            # metoda i ścieżka pochodzą od klienta -> usuwamy \r\n (CodeQL py/log-injection),
            # żeby nie dało się dopisać do logu fałszywej linii
            method = request.method.replace("\r\n", "").replace("\n", "")
            path = request.path.replace("\r\n", "").replace("\n", "")
            log.info("%s %s -> %s (%.1f ms)", method, path, response.status_code, ms)
        return response

    # W testach jednostkowych nie łączymy się z bazą.
    if not app.config["TESTING"]:
        db.init_db()

    log.info("Aplikacja uruchomiona: APP_ENV=%s, wersja=%s, kolor=%s",
             app.config["APP_ENV"], app.config["APP_VERSION"], app.config["APP_COLOR"])
    return app
