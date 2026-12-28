# =====================================================================
#  Jeden Dockerfile dla wszystkich mikroserwisów – serwis wybieramy argumentem SERVICE.
#  Każdy obraz zawiera tylko wspólny moduł `common`, kod SWOJEGO serwisu i jego zależności.
#
#    docker build --build-arg SERVICE=orders --build-arg APP_VERSION=1.0.0 -t orders .
#
#  APP_VERSION i GIT_SHA nadaje pipeline – serwis zwraca je w /version i /health,
#  więc po wdrożeniu da się sprawdzić, która wersja naprawdę działa.
# =====================================================================
FROM python:3.12-slim
ARG SERVICE
ARG APP_VERSION=dev
ARG GIT_SHA=local
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    SERVICE=${SERVICE} \
    APP_VERSION=${APP_VERSION} \
    GIT_SHA=${GIT_SHA}
LABEL org.opencontainers.image.title="lab10-${SERVICE}" \
      org.opencontainers.image.version="${APP_VERSION}" \
      org.opencontainers.image.revision="${GIT_SHA}"
WORKDIR /srv
COPY services/${SERVICE}/requirements.txt /tmp/requirements.txt
# po instalacji zależności usuwamy pip – w działającym kontenerze nie jest potrzebny,
# a jego SBOM (pip/_vendor/bom.cdx.json) zawiera setuptools 70.3.0 zgłaszany przez Trivy
RUN pip install --upgrade "pip>=26.2" && pip install -r /tmp/requirements.txt \
    && python -m pip uninstall -y -q pip
COPY services/common ./common
COPY services/${SERVICE} ./${SERVICE}
RUN useradd --uid 1000 --create-home app
USER app
EXPOSE 8000
# forma "sh -c", żeby podstawić zmienną SERVICE; exec -> proces Pythona dostaje sygnały (PID 1)
CMD ["sh", "-c", "exec python -m ${SERVICE}.main"]
