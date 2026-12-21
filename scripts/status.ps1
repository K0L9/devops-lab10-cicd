#Requires -Version 7
<#
  Stan środowiska: wersje typów aplikacji, kontenery i ostatnie wdrożenia.
    .\scripts\status.ps1 -Environment test [-Last 10]
#>
param(
    [Parameter(Mandatory)] [ValidateSet("test", "prod")] [string]$Environment,
    [int]$Last = 8
)
. "$PSScriptRoot\lib.ps1"
$ctx = Get-DeployContext $Environment
$state = Read-State $ctx

Write-Step "$($Environment.ToUpper()) – $($ctx.BaseUrl) – wersje (obecna / poprzednia)"
foreach ($c in $APP_TYPES.Keys) {
    Write-Host ("    {0,-14} {1,-22} poprzednia: {2}" -f $c, $state.current[$c], $state.previous[$c])
}
# compose wymaga wartości wszystkich zmiennych z pliku – do "ps" wystarczą tagi ze stanu i atrapy haseł
Set-TagVariables $state.current
foreach ($n in "DB_PASSWORD", "RABBITMQ_PASSWORD") { if (-not [Environment]::GetEnvironmentVariable($n)) { Set-Item "env:$n" "-" } }
Write-Step "Kontenery (docker compose ps)"
docker @($ctx.Compose) ps --format "table {{.Service}}\t{{.Image}}\t{{.Status}}" 2>&1 | ForEach-Object { Write-Host "    $_" }
Write-Step "Historia wdrożeń (ostatnie $Last)"
Read-History $ctx | Select-Object -Last $Last |
    Format-Table time, component, version, previous, result, reason, duration_s -AutoSize |
    Out-String -Width 160 | ForEach-Object { $_.TrimEnd() }
