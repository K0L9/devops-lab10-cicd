# =====================================================================
#  Frontend (PWA) + bramka API
#   etap build – Node: lint, testy jednostkowe, build (src -> dist)
#   etap final – alpine + nginx (użytkownik bez roota, port 8080)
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

# Etap końcowy: czysty Alpine + nginx z repozytorium Alpine.
# Historia (Trivy): nginx-unprivileged:1.27-alpine – 3 CRITICAL + 75 HIGH; 1.30.6-alpine – 4 CRITICAL
# (poprawka dopiero w 1.30.7, obraz jeszcze niewydany); alpine:3.24 + apk nginx 1.30.9 – 0 podatności.
FROM alpine:3.24
ARG APP_VERSION=dev
ARG GIT_SHA=local
LABEL org.opencontainers.image.title="lab10-web" \
      org.opencontainers.image.version="${APP_VERSION}" \
      org.opencontainers.image.revision="${GIT_SHA}"
RUN apk add --no-cache nginx && apk upgrade --no-cache && \
    rm -f /etc/nginx/http.d/default.conf && mkdir -p /usr/share/nginx/html
COPY nginx/nginx.conf /etc/nginx/nginx.conf
COPY nginx/default.conf /etc/nginx/http.d/default.conf
COPY --from=build /web/dist /usr/share/nginx/html
USER nginx
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=3 \
    CMD wget -qO- http://127.0.0.1:8080/healthz || exit 1
CMD ["nginx", "-g", "daemon off;"]
