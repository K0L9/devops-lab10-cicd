# =====================================================================
#  Frontend (PWA) + bramka API
#   etap build – Node: lint, testy jednostkowe, build (src -> dist)
#   etap final – nginx (wersja "unprivileged": działa jako użytkownik bez roota, port 8080)
# =====================================================================
FROM node:24-alpine AS build
ARG APP_VERSION=dev
ARG GIT_SHA=local
WORKDIR /web
COPY package.json ./
COPY src ./src
COPY scripts ./scripts
COPY test ./test
RUN mkdir reports && npm run lint && npm test && \
    APP_VERSION=${APP_VERSION} GIT_SHA=${GIT_SHA} npm run build

# 1.30 = aktualna gałąź stabilna nginx; 1.27 (Alpine 3.21) miała 3 CRITICAL + 75 HIGH wg Trivy
FROM nginxinc/nginx-unprivileged:1.30-alpine
ARG APP_VERSION=dev
ARG GIT_SHA=local
LABEL org.opencontainers.image.title="lab10-web" \
      org.opencontainers.image.version="${APP_VERSION}" \
      org.opencontainers.image.revision="${GIT_SHA}"
# poprawki bezpieczeństwa pakietów Alpine wydane po zbudowaniu obrazu bazowego
USER root
RUN apk upgrade --no-cache
USER 101
COPY nginx/default.conf /etc/nginx/conf.d/default.conf
COPY --from=build /web/dist /usr/share/nginx/html
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=3 \
    CMD wget -qO- http://127.0.0.1:8080/healthz || exit 1
