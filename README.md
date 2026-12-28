# Lab10 – budowanie, dostarczanie i wdrażanie różnych typów aplikacji (CI/CD)

DevOps, laboratorium 10 · Mykola Koval (22887)

Jedno repozytorium (monorepo) z trzema typami aplikacji i jednym pipeline'em CI/CD w GitHub Actions:

| typ aplikacji | katalog | technologia | artefakt |
|---|---|---|---|
| monolityczna | `monolith/` | Python 3.12, Flask, gunicorn, PostgreSQL | obraz `monolith` |
| mikroserwisy (kontenery) | `microservices/` | orders, payments, notifications + PostgreSQL, Redis, RabbitMQ | obrazy `orders`, `payments`, `notifications` |
| webowa / mobilna (PWA) | `web/` | HTML/JS bez frameworka, build w Node, nginx jako bramka API | obraz `web` + paczka `web-dist-<wersja>.tar.gz` |

Repozytorium artefaktów: **GitHub Packages (GHCR)** – `ghcr.io/k0l9/devops-lab10-cicd/<obraz>:<wersja>`.

## Struktura

```
.github/workflows/ci-cd.yml     pipeline: build → test → delivery (GHCR) → deploy (TEST/PROD) → release, notify
.github/workflows/codeql.yml    SAST – CodeQL (Python, JavaScript, workflow)
.github/workflows/rollback.yml  ręczny rollback / wdrożenie wybranej wersji
.github/zap-rules.tsv           reguły DAST (OWASP ZAP baseline)
monolith/  microservices/  web/ kod, Dockerfile i testy jednostkowe każdego typu aplikacji
tests/integration/              testy integracyjne całego systemu (przez bramkę nginx)
deploy/docker-compose.yml       definicja wdrożenia (jedna dla CI / TEST / PROD)
deploy/env/{ci,test,prod}.env   ustawienia środowisk (bez sekretów)
deploy/monitoring/              Prometheus + Pushgateway + Grafana (dashboard wdrożeń)
scripts/build.sh                lokalny build wszystkich artefaktów
scripts/deploy.ps1              wdrożenie (ręczne i z pipeline): health-check, obserwacja, auto-rollback
scripts/rollback.ps1            rollback do poprzedniej udanej wersji / wdrożenie konkretnej wersji
scripts/status.ps1              wersje, kontenery i historia wdrożeń środowiska
scripts/resolve-tags.sh         wybór wersji + pobranie obrazów z GHCR w pipeline
VERSION                         bazowa wersja semver (1.0.0)
```

## Wersjonowanie

| zdarzenie | wersja | tagi obrazu w GHCR |
|---|---|---|
| push `feature/*` | `1.0.0-feature-x.N` | wersja, `sha-abc1234`, `feature-x` |
| pull request | `1.0.0-prN.M` | wersja, `sha-…`, `pr-N` |
| push `develop` | `1.0.0-dev.N` | wersja, `sha-…`, `develop` |
| push `main` | `1.0.0-rc.N` | wersja, `sha-…`, `main` |
| tag `v1.2.3` | `1.2.3` | `1.2.3`, `1.2`, `latest`, `sha-…` + GitHub Release |

`N` = numer przebiegu pipeline. Wersja trafia do obrazu (`APP_VERSION`) i jest zwracana przez `/version`,
dzięki czemu po wdrożeniu da się sprawdzić, co naprawdę działa.

## Gałęzie → co robi pipeline

| gałąź | lint + SAST | testy jedn. | build → GHCR | testy integr. + Trivy | wdrożenie | DAST |
|---|---|---|---|---|---|---|
| `feature/*`, PR | ✔ | ✔ | ✔ | ✔ | – | – |
| `develop` | ✔ | ✔ | ✔ | ✔ | **TEST** automatycznie | ✔ ZAP |
| `main` | ✔ | ✔ | ✔ | ✔ | **PROD** po ręcznej aprobacie | – |
| tag `v*.*.*` | ✔ | ✔ | ✔ (semver) | ✔ | – (Release) | – |

Budowane, testowane jednostkowo i wdrażane są **tylko zmienione typy aplikacji** (`dorny/paths-filter`);
pozostałe zostają w dotychczasowej wersji.

## Uruchomienie lokalne

```bash
./scripts/build.sh 1.0.0-local                       # obrazy + dist/web-dist-1.0.0-local.tar.gz
```
```powershell
docker network create lab10-monitoring-test; docker network create lab10-monitoring-prod
$env:DB_PASSWORD = "..."; $env:RABBITMQ_PASSWORD = "..."
.\scripts\deploy.ps1 -Environment test -LocalImages -Monolith 1.0.0-local -Microservices 1.0.0-local -Web 1.0.0-local
```
Panel: http://localhost:8110 (TEST), http://localhost:8120 (PROD).

## Wdrożenie ręczne z rejestru (bez pipeline)

```powershell
gh auth token | docker login ghcr.io -u K0L9 --password-stdin      # token z zakresem read:packages
.\scripts\deploy.ps1 -Environment test -Monolith 1.0.0-dev.7
.\scripts\rollback.ps1 -Environment test -Component monolith       # powrót do poprzedniej udanej wersji
.\scripts\status.ps1 -Environment test
```

## Monitoring

```powershell
copy deploy\monitoring\.env.example deploy\monitoring\.env          # ustaw hasło admina Grafany
docker compose -p lab10-monitoring -f deploy/monitoring/docker-compose.yml up -d
```
Prometheus http://localhost:9095 · Pushgateway http://localhost:9096 · Grafana http://localhost:3005
(dashboard „Lab10 – wdrożenia i aplikacje”: dostępność, wersje na środowiskach, historia wdrożeń, ruch, błędy 5xx,
adnotacje wdrożeń na wykresach).

## Bezpieczeństwo w pipeline

* **SAST:** Bandit (Python, bramka MEDIUM+), CodeQL (`security-extended`) – wyniki w zakładce Security.
* **Skan obrazów:** Trivy (HIGH/CRITICAL z dostępną poprawką; CRITICAL przerywa pipeline); akcja przypięta do SHA commita.
* **DAST:** OWASP ZAP baseline na środowisku TEST po każdym wdrożeniu (brak nagłówków CSP/XFO/nosniff = błąd).
* Sekrety (`DB_PASSWORD`, `RABBITMQ_PASSWORD`) tylko w GitHub Environments (`test`, `production`).
