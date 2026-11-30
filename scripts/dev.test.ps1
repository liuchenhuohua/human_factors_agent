$ErrorActionPreference = "Stop"

$scriptPath = Join-Path (Split-Path -Parent $PSScriptRoot) "dev.ps1"
$output = (& $scriptPath -StatusOnly 2>&1) -join "`n"

if ($output -notmatch "Backend: (online|offline)") {
    throw "dev.ps1 did not report the backend status. Output: $output"
}
if ($output -notmatch "Frontend: (online|offline)") {
    throw "dev.ps1 did not report the frontend status. Output: $output"
}

Write-Output "dev.ps1 status contract passed"
