# scripts/dev.ps1 — Start the Umbra dev stack in separate terminal windows
#
# Usage:
#   .\scripts\dev.ps1              # start server + client + web dashboard
#   .\scripts\dev.ps1 -Setup       # run key setup first, then start
#   .\scripts\dev.ps1 -Only server # start only one component (server|client|web|api)
#   .\scripts\dev.ps1 -Stop        # kill all umbra dev processes

param(
    [switch]$Setup,
    [ValidateSet("server","client","api","web","all")]
    [string]$Only = "all",
    [switch]$Stop
)

Set-Location $PSScriptRoot\..
$Root = Get-Location

# ── Stop mode ────────────────────────────────────────────────────────────────
if ($Stop) {
    Write-Host "Stopping all Umbra dev processes..." -ForegroundColor Yellow
    Get-Process | Where-Object { $_.MainWindowTitle -match "umbra-(server|client|api|web)" } | Stop-Process -Force
    Get-Job -Name "umbra-*" -ErrorAction SilentlyContinue | Stop-Job | Remove-Job
    Write-Host "Done." -ForegroundColor Green
    exit 0
}

# ── Key setup ────────────────────────────────────────────────────────────────
if ($Setup -or -not (Test-Path "keys\server.key")) {
    Write-Host "Running key setup..." -ForegroundColor Cyan
    uv run python scripts/dev_setup.py
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Key setup failed. Aborting." -ForegroundColor Red
        exit 1
    }
}

# ── Helper: open a new PowerShell window for a daemon ───────────────────────
function Start-DevWindow {
    param([string]$Title, [string]$Command)
    Start-Process powershell -ArgumentList "-NoExit", "-Command",
        "Set-Location '$Root'; `$Host.UI.RawUI.WindowTitle = '$Title'; $Command"
}

# ── Start components ─────────────────────────────────────────────────────────
if ($Only -in @("server","all")) {
    Write-Host "[server] Starting on :9000 ..." -ForegroundColor Green
    Start-DevWindow "umbra-server" "uv run umbra start --config config\dev-server.toml"
    Start-Sleep -Milliseconds 800   # give server a moment to bind
}

if ($Only -in @("client","all")) {
    Write-Host "[client] Starting (SOCKS5 :1080, HTTP :8080) ..." -ForegroundColor Green
    Start-DevWindow "umbra-client" "uv run umbra start --config config\dev-client.toml"
}

if ($Only -eq "api") {
    Write-Host "[api]    Starting standalone API on :8081 ..." -ForegroundColor Green
    Start-DevWindow "umbra-api" "uv run uvicorn umbra.api.app:app --reload --port 8081 --reload-dir packages"
}
# Note: when running "all", the API is embedded inside the server/client daemons
# (daemon=self is passed to create_app), so no separate API process is needed.

if ($Only -in @("web","all")) {
    Write-Host "[web]    Starting Next.js dashboard on :3000 ..." -ForegroundColor Green
    Start-DevWindow "umbra-web" "Set-Location '$Root\packages\umbra-web'; pnpm dev"
}

Write-Host ""
Write-Host "Dev stack started. Endpoints:" -ForegroundColor Cyan
Write-Host "  Tunnel server  :9000  (raw-tcp)"
Write-Host "  SOCKS5 proxy   127.0.0.1:1080"
Write-Host "  HTTP proxy     127.0.0.1:8080"
Write-Host "  REST API       http://127.0.0.1:8081/docs  (embedded in server)"
Write-Host "  Web dashboard  http://localhost:3000"
Write-Host ""
Write-Host "Stop with: .\scripts\dev.ps1 -Stop"
