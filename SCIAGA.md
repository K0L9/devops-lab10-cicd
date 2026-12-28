# Ściąga – Lab10: pełny proces CI/CD

## Co zrobiliśmy
- **Monorepo** z trzema typami aplikacji:
  - `monolith`: Flask + PostgreSQL;
  - `microservices`: orders, payments, notifications oraz Redis i RabbitMQ;
  - `web`: PWA na nginx, który jest też bramą API.
- **GitHub Actions** (`ci-cd.yml`): prepare → lint + SAST → testy jednostkowe → build → GHCR → testy integracyjne ‖ Trivy → deploy TEST (develop) → DAST ZAP / deploy PROD (main, aprobata) / release (tag) → notify.
- **GHCR** jako repozytorium artefaktów. Każdy obraz ma tagi:
  - wersję semver (`1.1.1`, `1.1.1-rc.23`, `1.1.1-dev.21`, `1.1.1-pr5.N`);
  - `sha-xxxx`;
  - nazwę gałęzi;
  - `latest` (tylko przy wydaniu z tagu).
- **Build once, deploy many**: obraz budowany jest raz. Testy, Trivy, TEST i PROD robią `docker pull` tego samego obrazu.
- **paths-filter**: budujemy i wdrażamy tylko zmieniony typ aplikacji. Dla pozostałych `resolve-tags.sh` bierze ostatnią wersję z rejestru (z etykiety obrazu).
- **Środowiska GitHub**:
  - `test` bez ochrony;
  - `production` z wymaganym recenzentem i tylko z gałęzi `main`;
  - sekrety (hasła baz i RabbitMQ) osobno dla każdego środowiska.
- **Self-hosted runner** na moim PC wdraża przez `docker compose` (projekty `lab10-test` :8110 i `lab10-prod` :8120).
- **Monitoring wdrożenia** (`deploy.ps1`):
  - healthcheck kontenerów;
  - sprawdzenie przez bramę, czy działa oczekiwana wersja;
  - 30–45 s obserwacji `/health` co 3 s;
  - historia CSV i stan JSON;
  - metryki do Pushgateway → Prometheus → Grafana (dashboard i alerty).
- **Rollback dla każdego typu aplikacji**:
  - automatyczny w `deploy.ps1` (nieudany health-check);
  - automatyczny po nieudanym smoke-teście (`rollback.ps1 -MarkFailed`);
  - ręczny przez workflow `rollback.yml` (na PROD z aprobatą).
- **Bezpieczeństwo**: ruff, Bandit, CodeQL (Python, JS, Actions), Trivy, OWASP ZAP baseline. Wszystkie 287 alertów naprawione.
- **Demo błędu migracji (dev.11)**: CI zielone (pusta baza), na TEST błąd 500, więc smoke-test nie przeszedł i nastąpił automatyczny rollback.
- **Wydania**: v1.1.0 i v1.1.1 (patch z poprawkami bezpieczeństwa), oba z GitHub Release.

## Dlaczego tak
- Monorepo + paths-filter: jeden pipeline dla trzech typów aplikacji, bez przebudowywania wszystkiego przy każdej zmianie.
- Niezmienne tagi wersji do wdrożeń: wiadomo, co działa, a rollback to tylko pull starszego obrazu.
- `latest` tylko dla wydań: build z gałęzi nie nadpisze „oficjalnej” wersji.
- Aprobata i polityka gałęzi na `production`: nikt nie wdroży na PROD z feature-brancha ani bez zgody.
- Smoke-test po wdrożeniu: healthcheck nie wykrywa błędów logiki ani migracji (dev.11 był „healthy”).

## Najważniejsze komendy
```bash
git tag -a v1.1.1 -m "Wydanie 1.1.1" && git push origin v1.1.1     # wydanie
gh run list / gh run watch <id> / gh run view <id> --log            # przebiegi
gh workflow run rollback.yml --ref main -f environment=prod -f component=web -f version=   # rollback
gh workflow run rollback.yml --ref main -f environment=prod -f component=all -f version=1.1.1  # wdrożenie wersji
pwsh scripts/status.ps1 -Environment prod          # wersje, kontenery, historia
pwsh scripts/deploy.ps1 -Environment test -Monolith 1.1.1   # ręczne wdrożenie lokalne
pwsh scripts/rollback.ps1 -Environment test -Component monolith
./scripts/build.sh 1.1.1 monolith web             # lokalny build jak w pipeline
```
Monitoring: Grafana http://localhost:3005 (dashboard „Lab10 – wdrożenia i aplikacje”), Prometheus :9095, Pushgateway :9096.

## Pytania prowadzącego
1. **Skąd wiadomo, że na PROD trafia to samo, co było testowane?**
   Obraz jest budowany raz i pchany do GHCR. Testy integracyjne, Trivy i deploy robią `docker pull` tego samego tagu wersji. Wersja i commit są w obrazie (etykieta, `/health`, `/version`), a `deploy.ps1` po wdrożeniu sprawdza przez bramę, że działa oczekiwana wersja.
2. **Jak pipeline obsługuje różne typy aplikacji i gałęzie?**
   `dorny/paths-filter` wykrywa zmienione katalogi (`monolith/`, `microservices/`, `web/`) i tylko dla nich buduje macierz obrazów. Gałąź decyduje o reszcie:
   - feature/PR: build i testy;
   - develop: + wdrożenie TEST i DAST;
   - main: + wdrożenie PROD po aprobacie;
   - tag v*: wydanie semver i GitHub Release.
3. **Jak działa rollback i dlaczego per typ aplikacji?**
   Każdy typ ma własną wersję i własną historię. Wersji w historii, których ostatni wpis to porażka, rollback nie wybiera. Tryby rollbacku:
   - automatyczny w `deploy.ps1`, gdy nie przejdzie health-check, weryfikacja wersji albo obserwacja;
   - po nieudanym smoke-teście (oznacza wersję jako `failed_smoke`);
   - ręczny przez `rollback.yml`.

   Rollback to wdrożenie poprzedniego obrazu z GHCR, bez budowania.
4. **Czym różni się SAST od DAST i co znalazły?**
   - SAST analizuje kod bez uruchamiania:
     - Bandit: SQL sklejany z f-stringów;
     - CodeQL: log injection i akcje nieprzypięte do SHA.
   - Trivy skanuje zależności w obrazie: stare nginx, pip, Flask, requests, setuptools z SBOM pip.
   - DAST (OWASP ZAP) atakuje działającą aplikację na TEST: znalazł dane osobowe w URL (formularze GET), więc zmieniłem je na POST.
5. **Jak zabezpieczona jest produkcja?**
   - Środowisko `production` wymaga aprobaty recenzenta.
   - Wdrażać na nie można tylko z gałęzi `main`.
   - Sekrety są per środowisko (nie w repo, `.env` w `.gitignore`).
   - Akcje są przypięte do SHA, `GITHUB_TOKEN` ma minimalne uprawnienia (`packages: read` przy deploy).
   - Kontenery działają jako zwykły użytkownik, bez pip w obrazie.
   - Nagłówki bezpieczeństwa są w nginx.

## Ponowne uruchomienie środowiska (np. przed obroną)
Kontenery są zatrzymane (`docker compose stop`), dane i obrazy zostały. Przy włączonym Docker Desktop:
```powershell
docker compose -p lab10-monitoring start
docker compose -p lab10-test start
docker compose -p lab10-prod start
# runner GitHub Actions (potrzebny tylko, gdy pipeline ma wdrażać):
Start-Process C:\Users\koval\devops-labs\actions-runner-lab10\run.cmd -WorkingDirectory C:\Users\koval\devops-labs\actions-runner-lab10 -WindowStyle Minimized
```
Sprawdzenie: http://localhost:8120 (PROD), http://localhost:8110 (TEST), Grafana http://localhost:3005, `pwsh scripts/status.ps1 -Environment prod`.
