#Requires -Version 7
<#
  Ręczny rollback wybranego typu aplikacji (albo wszystkich) na TEST/PROD.

    .\scripts\rollback.ps1 -Environment prod -Component monolith            # do poprzedniej udanej wersji
    .\scripts\rollback.ps1 -Environment test -Component web -Version 1.0.0   # do konkretnej wersji

  Bez -Version: z historii wdrożeń wybierana jest ostatnia UDANA wersja inna niż obecna
  (dzięki temu dwa rollbacki z rzędu nie "skaczą" w kółko między dwiema wersjami).
  Sam rollback to zwykłe wdrożenie starszego obrazu z GHCR (deploy.ps1 -Reason rollback):
  obrazy w rejestrze są niezmienne, więc powrót trwa tyle, co docker pull + start kontenera.
  Uruchamia go też workflow .github/workflows/rollback.yml (przycisk "Run workflow").
#>
param(
    [Parameter(Mandatory)] [ValidateSet("test", "prod")] [string]$Environment,
    [ValidateSet("monolith", "microservices", "web", "all")] [string]$Component = "all",
    [string]$Version
)
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\lib.ps1"
$ctx = Get-DeployContext $Environment
$state = Read-State $ctx
$history = Read-History $ctx
$components = if ($Component -eq "all") { @($APP_TYPES.Keys) } else { @($Component) }

$targets = @{}
foreach ($c in $components) {
    $v = $Version
    if (-not $v) {
        $v = ($history | Where-Object {
                $_.component -eq $c -and $_.result -eq "success" -and $_.version -ne $state.current[$c]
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
