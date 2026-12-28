# Wspólne funkcje skryptów deploy.ps1 / rollback.ps1 / status.ps1 (dołączane przez ". lib.ps1").

# Typy aplikacji -> zmienna z tagiem obrazu w docker-compose.yml, kontenery, ścieżka z wersją
$APP_TYPES = [ordered]@{
    monolith      = @{ Var = "MONOLITH_TAG";      Services = @("monolith");                            Version = "/api/monolith/version" }
    microservices = @{ Var = "MICROSERVICES_TAG"; Services = @("orders", "payments", "notifications"); Version = "/api/orders/version" }
    web           = @{ Var = "WEB_TAG";           Services = @("web");                                 Version = "/version.json" }
}
# Co sprawdzamy w trakcie obserwacji po wdrożeniu (wszystko przez bramkę, jak użytkownik)
$HEALTH_URLS = @("/healthz", "/api/monolith/health", "/api/orders/health", "/api/payments/health")
$PUSHGATEWAY = if ($env:PUSHGATEWAY_URL) { $env:PUSHGATEWAY_URL } else { "http://localhost:9096" }

function Get-DeployContext([string]$Environment) {
    $root = (Resolve-Path "$PSScriptRoot\..").Path
    $envFile = "$root\deploy\env\$Environment.env"
    $port = ((Get-Content $envFile) -match '^WEB_PORT=') -replace 'WEB_PORT=', ''
    $stateDir = if ($env:LAB10_STATE) { $env:LAB10_STATE } else { Join-Path $HOME ".lab10" }
    New-Item -ItemType Directory -Force $stateDir | Out-Null
    return @{
        Env       = $Environment
        Project   = "lab10-$Environment"
        BaseUrl   = "http://localhost:$port"
        Compose   = @("compose", "--progress", "plain", "-p", "lab10-$Environment",
                      "--env-file", $envFile, "-f", "$root\deploy\docker-compose.yml")
        StateFile = Join-Path $stateDir "$Environment.json"
        History   = Join-Path $stateDir "$Environment-history.csv"
    }
}

function Write-Step([string]$Text, [string]$Color = "Cyan") { Write-Host "==> $Text" -ForegroundColor $Color }

# ------------------------------------------------------------------ stan i historia
function Read-State($ctx) {
    if (Test-Path $ctx.StateFile) {
        $s = Get-Content $ctx.StateFile -Raw | ConvertFrom-Json -AsHashtable
        return @{ current = $s.current ?? @{}; previous = $s.previous ?? @{} }
    }
    return @{ current = @{}; previous = @{} }
}

function Save-State($ctx, $state) {
    $state.updated = (Get-Date).ToString("s")
    $state | ConvertTo-Json -Depth 4 | Set-Content -Encoding utf8 $ctx.StateFile
}

function Merge-Tags($base, $from, $keys) {
    $r = @{}; foreach ($k in $base.Keys) { $r[$k] = $base[$k] }
    foreach ($k in $keys) { if ($from[$k]) { $r[$k] = $from[$k] } }
    return $r
}

function Add-History($ctx, $component, $version, $previous, $result, $reason, $duration) {
    $row = [pscustomobject]@{
        time = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss"); environment = $ctx.Env; component = $component
        version = $version; previous = $previous ?? ""; result = $result; reason = $reason
        duration_s = $duration; actor = $env:GITHUB_ACTOR ?? $env:USERNAME
        run = $env:GITHUB_RUN_ID ? "$env:GITHUB_SERVER_URL/$env:GITHUB_REPOSITORY/actions/runs/$env:GITHUB_RUN_ID" : "ręcznie"
    }
    $row | Export-Csv -Append -NoTypeInformation -Encoding utf8 $ctx.History
}

function Read-History($ctx) {
    if (Test-Path $ctx.History) { return @(Import-Csv $ctx.History) } else { return @() }
}

# ------------------------------------------------------------------ docker compose
function Set-TagVariables($tags) {
    foreach ($c in $APP_TYPES.Keys) { Set-Item "env:$($APP_TYPES[$c].Var)" ($tags[$c] ?? "") }
}

function Invoke-ComposeUp($ctx, $tags, $components) {
    # sieci monitoringu muszą istnieć (external w docker-compose.yml i w deploy/monitoring) – po jednej na środowisko
    foreach ($net in "lab10-monitoring-test", "lab10-monitoring-prod") {
        docker network inspect $net *> $null
        if ($LASTEXITCODE -ne 0) { docker network create $net | Out-Null }
    }
    $PSNativeCommandUseErrorActionPreference = $true
    Set-TagVariables $tags
    $services = @($components | ForEach-Object { $APP_TYPES[$_].Services })
    if ($ctx.LocalImages) {
        Write-Step "Obrazy lokalne (bez pobierania z rejestru)"
    } else {
        Write-Step "docker compose pull $($services -join ' ')   (obrazy z $env:REGISTRY)"
        docker @($ctx.Compose) pull --quiet @services
    }
    Write-Step "docker compose up -d $($services -join ' ')"
    docker @($ctx.Compose) up -d --remove-orphans @services 2>&1 | ForEach-Object { Write-Host "    $_" }
}

function Get-ContainerHealth([string]$name) {
    $PSNativeCommandUseErrorActionPreference = $false
    $s = docker inspect --format "{{.State.Status}}/{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}" $name 2>$null
    if ($LASTEXITCODE -ne 0) { return "missing/none" }
    return $s
}

function Wait-Healthy($ctx, $components, [int]$timeoutSec) {
    $names = @($components | ForEach-Object { $APP_TYPES[$_].Services } | ForEach-Object { "$($ctx.Project)-$_-1" })
    Write-Step "Health-check kontenerów (maks. $timeoutSec s): $($names -join ', ')"
    $deadline = (Get-Date).AddSeconds($timeoutSec)
    while ((Get-Date) -lt $deadline) {
        $states = @($names | ForEach-Object { Get-ContainerHealth $_ })
        Write-Host ("    " + (($names | ForEach-Object -Begin { $i = 0 } -Process { "$($_ -replace "^$($ctx.Project)-", '')=$($states[$i++])" }) -join "  "))
        # zdrowy = healthy albo (brak healthchecka i kontener działa – np. notifications)
        $bad = @($states | Where-Object { $_ -notin "running/healthy", "running/none" })
        if ($bad.Count -eq 0) { return $true }
        if ($states -match "unhealthy|exited|restarting|dead") {
            Write-Host "    kontener niezdrowy/zatrzymany – przerywam czekanie" -ForegroundColor Red
            return $false
        }
        Start-Sleep -Seconds 3
    }
    Write-Host "    przekroczony czas health-checku" -ForegroundColor Red
    return $false
}

function Get-Url([string]$url) {
    try {
        $r = Invoke-WebRequest -Uri $url -TimeoutSec 5 -SkipHttpErrorCheck
        return @{ Status = [int]$r.StatusCode; Body = $r.Content }
    } catch { return @{ Status = 0; Body = "$_" } }
}

function Test-Versions($ctx, $tags, $components) {
    Write-Step "Weryfikacja wersji przez bramkę $($ctx.BaseUrl)"
    foreach ($c in $components) {
        $url = $ctx.BaseUrl + $APP_TYPES[$c].Version
        $seen = "?"
        # do ~20 s – nginx odświeża adresy kontenerów z DNS Dockera co 10 s
        for ($i = 0; $i -lt 10; $i++) {
            $r = Get-Url $url
            if ($r.Status -eq 200) { $seen = ($r.Body | ConvertFrom-Json).version }
            if ($seen -eq $tags[$c]) { break }
            Start-Sleep -Seconds 2
        }
        $ok = $seen -eq $tags[$c]
        Write-Host ("    {0,-14} oczekiwana {1,-22} działa {2}" -f $c, $tags[$c], $seen) -ForegroundColor ($ok ? "Gray" : "Red")
        if (-not $ok) { return $false }
    }
    return $true
}

function Watch-Health($ctx, [int]$seconds) {
    if ($seconds -le 0) { return $true }
    Write-Step "Obserwacja po wdrożeniu: $seconds s, /health wszystkich komponentów co 3 s"
    $end = (Get-Date).AddSeconds($seconds); $checks = 0; $errors = 0
    while ((Get-Date) -lt $end) {
        foreach ($p in $HEALTH_URLS) {
            $checks++
            $r = Get-Url ($ctx.BaseUrl + $p)
            if ($r.Status -ne 200) { $errors++; Write-Host "    BŁĄD $p -> HTTP $($r.Status)" -ForegroundColor Red }
        }
        Start-Sleep -Seconds 3
    }
    Write-Host "    sprawdzeń: $checks, błędów: $errors" -ForegroundColor ($errors ? "Red" : "Gray")
    return $errors -eq 0
}

function Show-Logs($ctx, $components) {
    $PSNativeCommandUseErrorActionPreference = $false
    $services = @($components | ForEach-Object { $APP_TYPES[$_].Services })
    Write-Step "Ostatnie logi: $($services -join ', ')" Yellow
    docker @($ctx.Compose) logs --tail 15 --no-color @services 2>&1 | ForEach-Object { Write-Host "    $_" }
}

function Show-Versions($tags) {
    foreach ($c in $APP_TYPES.Keys) { Write-Host ("    {0,-14} {1}" -f $c, $tags[$c]) }
}

# ------------------------------------------------------------------ monitoring + pipeline
function Send-DeployMetric($ctx, $component, $version, $result, $duration) {
    # Prometheus Pushgateway: ostatnie wdrożenie danego komponentu na danym środowisku.
    # Grafana pokazuje z tego tabelę wdrożeń i adnotacje na wykresach.
    $ts = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
    $body = "lab10_deployment_timestamp_seconds{version=`"$version`",result=`"$result`"} $ts`n" +
            "lab10_deployment_duration_seconds{version=`"$version`",result=`"$result`"} $duration`n" +
            "lab10_deployment_success $([int]($result -eq 'success'))`n"
    try {
        Invoke-RestMethod -Method Post -ContentType "text/plain" -TimeoutSec 3 -Body $body `
            -Uri "$PUSHGATEWAY/metrics/job/lab10_deploy/environment/$($ctx.Env)/component/$component" | Out-Null
    } catch { Write-Host "    (Pushgateway niedostępny – metryka wdrożenia pominięta)" -ForegroundColor DarkGray }
}

function Write-Summary($ctx, $tags, $deployed, $status, $duration) {
    if (-not $env:GITHUB_STEP_SUMMARY) { return }
    $lines = @("### $($ctx.Env.ToUpper()): $status ($duration s) – $($ctx.BaseUrl)", "",
               "| typ aplikacji | wersja | zmieniony w tym wdrożeniu |", "|---|---|---|")
    foreach ($c in $APP_TYPES.Keys) { $lines += "| $c | ``$($tags[$c])`` | $(if ($c -in $deployed) { 'tak' } else { '' }) |" }
    $lines += ""
    $lines | Out-File -Append -Encoding utf8 $env:GITHUB_STEP_SUMMARY
}

function Set-Output($name, $value) {
    if ($env:GITHUB_OUTPUT) { "$name=$value" | Out-File -Append -Encoding utf8 $env:GITHUB_OUTPUT }
}
