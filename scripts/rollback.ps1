#Requires -Version 7
<#
  Ręczny rollback wybranego typu aplikacji (albo wszystkich) na TEST/PROD.

    .\scripts\rollback.ps1 -Environment prod -Component monolith            # do poprzedniej udanej wersji
    .\scripts\rollback.ps1 -Environment test -Component web -Version 1.0.0   # do konkretnej wersji

  Bez -Version: z historii wdrożeń wybierana jest ostatnia UDANA wersja inna niż obecna
  (dzięki temu dwa rollbacki z rzędu nie "skaczą" w kółko między dwiema wersjami), z pominięciem
  wersji, których ostatni wpis w historii to porażka (failed, failed_smoke, rollback_failed).
  -MarkFailed: obecna wersja jest najpierw oznaczana w historii jako failed_smoke (pipeline robi to,
  gdy wdrożenie przeszło health-check, ale nie przeszło smoke-testów).
  Sam rollback to zwykłe wdrożenie starszego obrazu z GHCR (deploy.ps1 -Reason rollback):
  obrazy w rejestrze są niezmienne, więc powrót trwa tyle, co docker pull + start kontenera.
  Uruchamia go też workflow .github/workflows/rollback.yml (przycisk "Run workflow").
#>
param(
    [Parameter(Mandatory)] [ValidateSet("test", "prod")] [string]$Environment,
    [ValidateSet("monolith", "microservices", "web", "all")] [string]$Component = "all",
    [string]$Version,
    [switch]$MarkFailed
)
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\lib.ps1"
$ctx = Get-DeployContext $Environment
$state = Read-State $ctx
$history = Read-History $ctx
$components = if ($Component -eq "all") { @($APP_TYPES.Keys) } else { @($Component) }

if ($MarkFailed) {
    foreach ($c in $components) {
        if ($state.current[$c]) { Add-History $ctx $c $state.current[$c] "" "failed_smoke" "smoke-test" 0 }
    }
    $history = Read-History $ctx
}
# wersje "spalone" – ich OSTATNI wpis w historii to porażka (np. dev.11: success z health-checku,
# potem failed_smoke). Wersja, która raz padła z innego powodu (np. awaria RabbitMQ przy pierwszym
# wdrożeniu PROD), a potem wdrożyła się poprawnie, nadal jest dobrym celem rollbacku.
$bad = @($history | Group-Object { "$($_.component)=$($_.version)" } |
         Where-Object { ($_.Group | Select-Object -Last 1).result -in "failed", "failed_smoke", "rollback_failed" } |
         ForEach-Object Name)

$targets = @{}
foreach ($c in $components) {
    $v = $Version
    if (-not $v) {
        $v = ($history | Where-Object {
                $_.component -eq $c -and $_.result -eq "success" -and $_.version -ne $state.current[$c] -and
                "$c=$($_.version)" -notin $bad
            } | Select-Object -Last 1).version
    }
    if (-not $v) { Write-Host "  $c – brak wcześniejszej udanej wersji, pomijam" -ForegroundColor Yellow; continue }
    Write-Host ("  {0,-14} {1} -> {2}" -f $c, $state.current[$c], $v)
    $targets[$c] = $v
}
if ($targets.Count -eq 0) { throw "Nie ma do czego wrócić" }

& "$PSScriptRoot\deploy.ps1" -Environment $Environment -Reason "rollback" -NoRollback `
    -Monolith $targets["monolith"] -Microservices $targets["microservices"] -Web $targets["web"]
exit $LASTEXITCODE
