# syntax=docker/dockerfile:1
# =====================================================================
#  Wieloetapowy (multi-stage) Dockerfile
#
#   builder      – instaluje zależności produkcyjne do wirtualnego środowiska /opt/venv
#   builder-dev  – j.w. + pytest/requests (do dev i testów)
#   base         – czysty python:slim + użytkownik bez uprawnień roota
#   dev          – Flask z debuggerem i hot reload           (target: dev)
#   test         – obraz uruchamiający pytest                (target: test)
#   prod         – gunicorn, tylko kod + venv produkcyjny   (target: prod, domyślny)
#
#  Do obrazu końcowego trafia tylko gotowy /opt/venv – bez pip cache,
#  bez narzędzi budowania i bez zależności testowych.
# =====================================================================
ARG PYTHON_VERSION=3.12

# ---------- Etap 1: builder ----------
FROM python:${PYTHON_VERSION}-slim AS builder
ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
# aktualny pip w venv (Trivy: stary pip 25.0 miał podatności HIGH)
RUN pip install --upgrade "pip>=26.2"
WORKDIR /build
# Najpierw tylko pliki zależności -> warstwa z pakietami jest cache'owana,
# dopóki requirements.txt się nie zmieni (zmiana kodu nie reinstaluje pakietów).
COPY requirements.txt .
RUN pip install -r requirements.txt

# ---------- Etap 2: builder-dev ----------
FROM builder AS builder-dev
COPY requirements-dev.txt .
RUN pip install -r requirements-dev.txt

# ---------- Etap 3: base ----------
FROM python:${PYTHON_VERSION}-slim AS base
ARG APP_VERSION=1.0.0
# commit, z którego zbudowano obraz (pipeline przekazuje github.sha)
ARG GIT_SHA=local
ENV GIT_SHA=${GIT_SHA}
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    APP_VERSION=${APP_VERSION}
LABEL org.opencontainers.image.title="lab10-monolith" \
      org.opencontainers.image.version="${APP_VERSION}" \
      org.opencontainers.image.revision="${GIT_SHA}"
# pip systemowy obrazu python:slim też aktualizujemy (skaner widzi go w /usr/local)
RUN pip install --no-cache-dir --upgrade "pip>=26.2" && useradd --create-home --uid 1000 appuser
WORKDIR /srv
EXPOSE 5000

# ---------- Etap 4: dev ----------
FROM base AS dev
ENV APP_ENV=development \
    FLASK_DEBUG=1
COPY --from=builder-dev /opt/venv /opt/venv
COPY app ./app
COPY tests ./tests
COPY pytest.ini .
USER appuser
# --debug = debugger + automatyczny reload po zmianie plików
CMD ["flask", "--app", "app:create_app", "run", "--host", "0.0.0.0", "--port", "5000", "--debug"]

# ---------- Etap 5: test ----------
FROM dev AS test
ENV APP_ENV=test
CMD ["pytest", "-v", "--junitxml=/srv/reports/junit.xml"]

# ---------- Etap 6: prod (ostatni = domyślny) ----------
FROM base AS prod
ENV APP_ENV=production
COPY --from=builder /opt/venv /opt/venv
COPY app ./app
# pip nie jest potrzebny w działającym kontenerze – usuwamy go (systemowy i z venv).
# Mniejsza powierzchnia ataku, a Trivy przestaje zgłaszać setuptools 70.3.0
# z SBOM-u dołączonego do pip (pip/_vendor/bom.cdx.json).
RUN /usr/local/bin/python -m pip uninstall -y -q pip && /opt/venv/bin/python -m pip uninstall -y -q pip
USER appuser
HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:5000/health', timeout=2).status == 200 else 1)"
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "2", "--access-logfile", "-", "app:create_app()"]
