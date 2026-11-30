param(
    [switch]$StatusOnly,
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"

# Windows PowerShell 5.1 does not always pre-load the HTTP client assembly.
Add-Type -AssemblyName System.Net.Http

$projectRoot = $PSScriptRoot
$backendPath = Join-Path $projectRoot "backend"
$frontendPath = Join-Path $projectRoot "frontend"
$backendUrl = "http://127.0.0.1:8000"
$frontendUrl = "http://localhost:3000"

function Test-HttpEndpoint {
    param([Parameter(Mandatory)][string]$Url)

    $handler = [System.Net.Http.HttpClientHandler]::new()
    $handler.UseProxy = $false
    $client = [System.Net.Http.HttpClient]::new($handler)
    $client.Timeout = [TimeSpan]::FromSeconds(2)
    try {
        $response = $client.GetAsync($Url).GetAwaiter().GetResult()
        return $response.IsSuccessStatusCode
    }
    catch {
        return $false
    }
    finally {
        $client.Dispose()
        $handler.Dispose()
    }
}

function Write-ServiceStatus {
    param(
        [Parameter(Mandatory)][string]$Name,
        [Parameter(Mandatory)][bool]$Online,
        [Parameter(Mandatory)][string]$Url
    )

    $state = if ($Online) { "online" } else { "offline" }
    Write-Output "${Name}: $state ($Url)"
}

function Start-DevWindow {
    param(
        [Parameter(Mandatory)][string]$Title,
        [Parameter(Mandatory)][string]$WorkingDirectory,
        [Parameter(Mandatory)][string]$Command
    )

    $shellPath = (Get-Process -Id $PID).Path
    $safeTitle = $Title.Replace("'", "''")
    $safeDirectory = $WorkingDirectory.Replace("'", "''")
    $startupCommand = (
        "`$Host.UI.RawUI.WindowTitle = '$safeTitle'; " +
        "Set-Location -LiteralPath '$safeDirectory'; " +
        $Command
    )
    Start-Process -FilePath $shellPath -ArgumentList @(
        "-NoExit",
        "-NoProfile",
        "-Command",
        $startupCommand
    )
}

function Wait-ForEndpoint {
    param(
        [Parameter(Mandatory)][string]$Url,
        [int]$TimeoutSeconds = 45
    )

    $deadline = [DateTime]::UtcNow.AddSeconds($TimeoutSeconds)
    while ([DateTime]::UtcNow -lt $deadline) {
        if (Test-HttpEndpoint $Url) {
            return $true
        }
        Start-Sleep -Seconds 1
    }
    return $false
}

$backendOnline = Test-HttpEndpoint "$backendUrl/api/health"
$frontendOnline = Test-HttpEndpoint $frontendUrl
Write-ServiceStatus "Backend" $backendOnline $backendUrl
Write-ServiceStatus "Frontend" $frontendOnline $frontendUrl

if ($StatusOnly) {
    return
}

if (-not $backendOnline) {
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        throw "uv is not installed or is not available in PATH."
    }
    Write-Output "Starting backend in a new PowerShell window..."
    Start-DevWindow `
        -Title "Human Factors Assistant - Backend" `
        -WorkingDirectory $backendPath `
        -Command "uv run uvicorn app.main:app --host 127.0.0.1 --port 8000"
}

if (-not $frontendOnline) {
    if (-not (Get-Command npx -ErrorAction SilentlyContinue)) {
        throw "Node.js/npm is not installed or npx is not available in PATH."
    }
    Write-Output "Starting frontend in a new PowerShell window..."
    Start-DevWindow `
        -Title "Human Factors Assistant - Frontend" `
        -WorkingDirectory $frontendPath `
        -Command "npx --yes pnpm@11.25.0 dev"
}

$backendOnline = Wait-ForEndpoint "$backendUrl/api/health"
$frontendOnline = Wait-ForEndpoint $frontendUrl

Write-Output ""
Write-ServiceStatus "Backend" $backendOnline $backendUrl
Write-ServiceStatus "Frontend" $frontendOnline $frontendUrl

if (-not $backendOnline -or -not $frontendOnline) {
    throw "A development service did not become ready. Check its PowerShell window for errors."
}

if (-not $NoBrowser) {
    Start-Process $frontendUrl
}

Write-Output "Development workspace is ready: $frontendUrl"
