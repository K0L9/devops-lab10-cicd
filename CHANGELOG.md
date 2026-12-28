# Historia zmian

## 1.1.1
- bezpieczeństwo: obrazy monolitu i mikroserwisów bez `pip` w warstwie uruchomieniowej (Trivy: setuptools 70.3.0 z SBOM pip, CVE-2025-47273 HIGH)
- monolit: neutralizacja `\r\n` także w metodzie HTTP zapisywanej do logu (CodeQL `py/log-injection`)
- rollback: wersja jest „spalona” tylko wtedy, gdy jej ostatni wpis w historii to porażka

## 1.1.0
- monolit: autor notatki (`notes.author`, migracja z wartością domyślną), błąd migracji widoczny w `/health`
- web: formularze metodą POST (znalezisko OWASP ZAP 10024)
- wdrożenia: osobna sieć monitoringu dla każdego środowiska, healthcheck RabbitMQ jako użytkownik `rabbitmq`
- rollback: pomijanie wersji oznaczonych jako nieudane (`failed`, `failed_smoke`)

## 1.0.0
- monolit (Flask + PostgreSQL), mikroserwisy (orders, payments, notifications), panel web (PWA)
- pipeline CI/CD: GHCR, testy jednostkowe i integracyjne, Bandit, CodeQL, Trivy, OWASP ZAP, TEST/PROD, release
