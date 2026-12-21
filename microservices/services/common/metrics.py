"""
Wspólne endpointy techniczne mikroserwisów: /metrics (Prometheus) i /version.

`instrument(app, service)` podpina do aplikacji Flask:
  - licznik żądań  `ms_requests_total{service, method, path, status}`,
  - metrykę `ms_info{service, version, app_env}` = 1 – Grafana pokazuje z niej,
    która wersja działa na którym środowisku (monitoring wdrożeń),
  - endpointy GET /metrics i GET /version.
"""
import os
import socket

from flask import Flask, jsonify, request
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, generate_latest

REQUESTS = Counter("ms_requests_total", "Liczba żądań HTTP", ["service", "method", "path", "status"])
INFO = Gauge("ms_info", "Wersja i środowisko serwisu", ["service", "version", "app_env"])


def version_info(service: str) -> dict:
    return {
        "service": service,
        "version": os.getenv("APP_VERSION", "dev"),
        "commit": os.getenv("GIT_SHA", "local")[:7],
        "app_env": os.getenv("APP_ENV", "development"),
        "hostname": socket.gethostname(),
    }


def instrument(app: Flask, service: str) -> None:
    info = version_info(service)
    INFO.labels(service, info["version"], info["app_env"]).set(1)

    @app.after_request
    def _count(response):
        # url_rule = szablon ścieżki (/orders/<int:order_id>), żeby nie tworzyć serii dla każdego ID
        path = request.url_rule.rule if request.url_rule else "other"
        if path != "/metrics":
            REQUESTS.labels(service, request.method, path, response.status_code).inc()
        return response

    @app.get("/metrics")
    def metrics():
        return generate_latest(), 200, {"Content-Type": CONTENT_TYPE_LATEST}

    @app.get("/version")
    def version():
        return jsonify(version_info(service))
