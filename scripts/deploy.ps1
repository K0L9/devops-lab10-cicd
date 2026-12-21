#Requires -Version 7
<#
  Wdrożenie wybranych typów aplikacji (monolit / mikroserwisy / web) na środowisko TEST albo PROD.
  Ten sam skrypt uruchamia pipeline (jobs deploy-test / deploy-prod) i człowiek (wdrożenie ręczne).

  Przykłady:
    .\scripts\deploy.ps1 -Environment test -Monolith 1.0.0-dev.12
    .\scripts\deploy.ps1 -Environment prod -Monolith 1.1.0 -Microservices 1.1.0 -Web 1.1.0
  Pusty parametr = ten typ aplikacji zostaje w obecnej wersji. Wersja równa obecnej = brak zmian.

  Kroki:
    1. pobranie obrazów z rejestru GHCR (docker compose pull) i start nowych kontenerów,
    2. health-check: Docker HEALTHCHECK każdego kontenera (maks. HealthTimeoutSec),
    3. weryfikacja wersji: /version przez bramkę = wersja, którą wdrażamy,
    4. obserwacja po wdrożeniu (WatchSec): co 3 s /health wszystkich komponentów – zero błędów,
    5a. OK  -> zapis stanu (obecna + poprzednia wersja), historia, metryki do Pushgateway,
    5b. BŁĄD -> AUTOMATYCZNY ROLLBACK do poprzednich wersji i kod wyjścia 1 (pipeline = czerwony).

  Sekrety: zmienne środowiskowe DB_PASSWORD i RABBITMQ_PASSWORD (w pipeline z GitHub Environments).
  Stan i historia wdrożeń: $HOME\.lab10\<env>.json i <env>-history.csv (poza repozytorium).
#>
param(
    [Parameter(Mandatory)] [ValidateSet("test", "prod")] [string]$Environment,
    [string]$Monolith,
    [string]$Microservices,
    [string]$Web,
    [string]$Registry = $(if ($env:REGISTRY) { $env:REGISTRY } else { "ghcr.io/k0l9/devops-lab10-cicd" }),
    [int]$HealthTimeoutSec = 150,
    [int]$WatchSec = 30,
    [string]$Reason = "deploy",
    [switch]$NoRollback,
    [switch]$LocalImages        # obrazy zbudowane lokalnie (scripts/build.sh) – bez docker pull z GHCR
)
$ErrorActionPreference = "Stop"
$PSNativeCommandUseErrorActionPreference = $true      # błąd komendy natywnej (docker) = wyjątek

. "$PSScriptRoot\lib.ps1"
$ctx = Get-DeployContext $Environment
$ctx.LocalImages = [bool]$LocalImages

# ------------------------------------------------------------------ co wdrażamy
foreach ($name in "DB_PASSWORD", "RABBITMQ_PASSWORD") {
    if (-not [Environment]::GetEnvironmentVariable($name)) { throw "Brak zmiennej $name (sekret środowiska)" }
}
$env:REGISTRY = $Registry
$state = Read-State $ctx
$current = $state.current
$requested = @{ monolith = $Monolith; microservices = $Microservices; web = $Web }
$toDeploy = @($APP_TYPES.Keys | Where-Object { $requested[$_] -and $requested[$_] -ne $current[$_] })

if ($toDeploy.Count -eq 0) {
    Write-Step "Środowisko $Environment jest aktualne – nic do wdrożenia" Green
    Show-Versions $current
    exit 0
}
$target = @{}
foreach ($c in $APP_TYPES.Keys) { $target[$c] = if ($c -in $toDeploy) { $requested[$c] } else { $current[$c] } }
$missing = @($APP_TYPES.Keys | Where-Object { -not $target[$_] })
if ($missing) { throw "Brak wersji dla: $($missing -join ', ') – przy pierwszym wdrożeniu podaj wszystkie typy aplikacji" }

Write-Step "Wdrożenie na $($Environment.ToUpper()) ($($ctx.BaseUrl)), powód: $Reason"
foreach ($c in $toDeploy) { Write-Host ("    {0,-14} {1,-22} -> {2}" -f $c, ($current[$c] ?? "(brak)"), $target[$c]) }

# ------------------------------------------------------------------ wdrożenie + weryfikacja
$timer = [Diagnostics.Stopwatch]::StartNew()
$ok = $false
try {
    Invoke-ComposeUp $ctx $target $toDeploy
    $ok = (Wait-Healthy $ctx $toDeploy $HealthTimeoutSec) -and
          (Test-Versions $ctx $target $toDeploy) -and
          (Watch-Health $ctx $WatchSec)
} catch {
    Write-Host "BŁĄD: $_" -ForegroundColor Red
}
$duration = [int]$timer.Elapsed.TotalSeconds

if ($ok) {
    foreach ($c in $toDeploy) {
        Add-History $ctx $c $target[$c] $current[$c] "success" $Reason $duration
        Send-DeployMetric $ctx $c $target[$c] "success" $duration
    }
    $state.previous = Merge-Tags $state.previous $current $toDeploy
    $state.current = $target
    Save-State $ctx $state
    Write-Step "OK: wdrożono w $duration s – $($ctx.BaseUrl)" Green
    Show-Versions $target
    Write-Summary $ctx $target $toDeploy "✅ wdrożono" $duration
    Set-Output "deployed" ($toDeploy -join ",")
    exit 0
}

# ------------------------------------------------------------------ automatyczny rollback
foreach ($c in $toDeploy) {
    Add-History $ctx $c $target[$c] $current[$c] "failed" $Reason $duration
    Send-DeployMetric $ctx $c $target[$c] "failed" $duration
}
Show-Logs $ctx $toDeploy
$canRollback = -not $NoRollback -and -not @($toDeploy | Where-Object { -not $current[$_] })
if (-not $canRollback) {
    Write-Step "WDROŻENIE NIEUDANE – brak automatycznego rollbacku (pierwsze wdrożenie albo -NoRollback)" Red
    Write-Summary $ctx $target $toDeploy "❌ nieudane (bez rollbacku)" $duration
    exit 1
}
Write-Step "WDROŻENIE NIEUDANE – AUTOMATYCZNY ROLLBACK do poprzednich wersji" Red
Invoke-ComposeUp $ctx $current $toDeploy
$back = (Wait-Healthy $ctx $toDeploy $HealthTimeoutSec) -and (Test-Versions $ctx $current $toDeploy)
foreach ($c in $toDeploy) {
    Add-History $ctx $c $current[$c] $target[$c] ($back ? "rollback" : "rollback_failed") "auto-rollback" 0
    Send-DeployMetric $ctx $c $current[$c] "rollback" 0
}
Show-Versions $current
Write-Summary $ctx $current $toDeploy ($back ? "↩️ nieudane – automatyczny rollback OK" : "❌ rollback nieudany") $duration
Write-Step ($back ? "Rollback zakończony – działa poprzednia wersja" : "ROLLBACK NIEUDANY – wymagana interwencja") ($back ? "Yellow" : "Red")
exit 1
