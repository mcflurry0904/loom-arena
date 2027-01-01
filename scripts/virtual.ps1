# Launch only the local virtual drivers. Reuse existing services and stop only jobs started here.
param([int]$ActionsPerSlot = 24, [string]$Baseline)
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$services = @()
$hadNoProxy = Test-Path Env:NO_PROXY
$previousNoProxy = $env:NO_PROXY
function Test-ArenaEndpoint([string]$Uri) {
    try {
        $params = @{ Uri = $Uri; TimeoutSec = 2 }
        if ($PSVersionTable.PSVersion.Major -ge 7) {
            $params.NoProxy = $true
        }
        $null = Invoke-RestMethod @params
        return $true
    } catch { return $false }
}
function Wait-ArenaService([string]$Uri, $Job) {
    for ($i = 0; $i -lt 60; $i++) {
        if (Test-ArenaEndpoint $Uri) { return }
        if ($Job.State -ne "Running") { Receive-Job -Job $Job; break }
        Start-Sleep -Milliseconds 500
    }
    throw "Unable to start $Uri"
}
Push-Location $root
try {
    $env:NO_PROXY = "127.0.0.1,localhost"
    $stage = "http://127.0.0.1:8770/api/slots"
    $gateway = "http://127.0.0.1:8760/health"
    if (-not (Test-ArenaEndpoint $stage)) {
        $services += Start-Job -WorkingDirectory $root -ScriptBlock {
            $env:PYTHONDONTWRITEBYTECODE = "1"
            virtual-loom serve --config ../virtual-loom-3d/config/presets/matrix_8.yaml
        }
        Wait-ArenaService $stage $services[-1]
    }
    if (-not (Test-ArenaEndpoint $gateway)) {
        $services += Start-Job -WorkingDirectory $root -ScriptBlock {
            $env:PYTHONDONTWRITEBYTECODE = "1"
            loom-gateway serve --config ../loom-gateway/config/presets/virtual.yaml
        }
        Wait-ArenaService $gateway $services[-1]
    }
    $options = @("probe","--preset","virtual","--strategy","naive_round_robin","--actions-per-slot",$ActionsPerSlot)
    if ($Baseline) { $options += @("--baseline",$Baseline) }
    & .\.venv\Scripts\loom-arena.exe @options
    if ($LASTEXITCODE -ne 0) { throw "Virtual probe failed" }
} finally {
    foreach ($job in $services) {
        Stop-Job -Job $job
        Remove-Job -Job $job
    }
    if ($hadNoProxy) {
        $env:NO_PROXY = $previousNoProxy
    } else {
        Remove-Item Env:NO_PROXY -ErrorAction SilentlyContinue
    }
    Pop-Location
}
