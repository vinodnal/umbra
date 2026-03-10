#Requires -Version 5.1
<#
.SYNOPSIS
    One-click Umbra production deployment (Windows / PowerShell)

.DESCRIPTION
    Checks prerequisites, sets up .env and umbra.toml, then starts the Docker
    Compose stack and prints an access summary.

.PARAMETER Tls
    Also start the Caddy TLS overlay (docker-compose.tls.yml).

.PARAMETER Down
    Tear down the running stack.

.PARAMETER Update
    Pull latest images and redeploy.

.EXAMPLE
    .\scripts\deploy.ps1
    .\scripts\deploy.ps1 -Tls
    .\scripts\deploy.ps1 -Down
    .\scripts\deploy.ps1 -Update
#>
[CmdletBinding()]
param(
    [switch]$Tls,
    [switch]$Down,
    [switch]$Update
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Write-Info    { param([string]$Msg) Write-Host "[umbra] $Msg" -ForegroundColor Cyan   }
function Write-Success { param([string]$Msg) Write-Host "[umbra] $Msg" -ForegroundColor Green  }
function Write-Warn    { param([string]$Msg) Write-Host "[umbra] $Msg" -ForegroundColor Yellow }
function Write-Fail    { param([string]$Msg) Write-Error "[umbra] $Msg"                         }

# ── Locate repo root ─────────────────────────────────────────────────────────
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

# ── Prerequisite checks ───────────────────────────────────────────────────────
function Test-Prerequisites {
    Write-Info "Checking prerequisites..."
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        Write-Fail "docker is not installed. See https://docs.docker.com/get-docker/"
    }
    $null = docker compose version 2>&1
    if ($LASTEXITCODE -ne 0) {
        Write-Fail "Docker Compose plugin v2 is required. Run: docker compose version"
    }
    Write-Success "Prerequisites OK"
}

# ── Generate random hex string ────────────────────────────────────────────────
function New-RandomHex {
    param([int]$Length = 32)
    $bytes = [byte[]]::new($Length)
    [System.Security.Cryptography.RandomNumberGenerator]::Fill($bytes)
    -join ($bytes | ForEach-Object { $_.ToString("x2") })
}

# ── Ensure .env exists ────────────────────────────────────────────────────────
function Initialize-Env {
    if (-not (Test-Path ".env")) {
        Write-Info "Creating .env from .env.example..."
        Copy-Item ".env.example" ".env"

        $ApiKey   = New-RandomHex -Length 32
        $GrafPass = (New-RandomHex -Length 10)

        $content = Get-Content ".env" -Raw
        $content = $content -replace "changeme-generate-with-openssl-rand-hex-32", $ApiKey
        $content = $content -replace "^GRAFANA_PASSWORD=changeme", "GRAFANA_PASSWORD=$GrafPass"
        Set-Content ".env" $content -NoNewline

        Write-Warn "Generated random UMBRA_API_API_KEY and GRAFANA_PASSWORD."
        Write-Warn "They are saved in .env — keep that file secret and out of version control."
    } else {
        Write-Info ".env already exists — skipping generation."
    }
}

# ── Ensure umbra.toml exists ──────────────────────────────────────────────────
function Initialize-Config {
    if (-not (Test-Path "umbra.toml")) {
        Write-Info "Creating umbra.toml from umbra.toml.example..."
        Copy-Item "umbra.toml.example" "umbra.toml"
        Write-Warn "Edit umbra.toml before running in production."
    } else {
        Write-Info "umbra.toml already exists — skipping."
    }
}

# ── Build compose command array ───────────────────────────────────────────────
function Get-ComposeArgs {
    $args = @("-f", "docker-compose.yml")
    if ($Tls) { $args += @("-f", "docker-compose.tls.yml") }
    return $args
}

# ── Tear down ─────────────────────────────────────────────────────────────────
function Invoke-Down {
    Write-Info "Stopping Umbra stack..."
    $composeArgs = Get-ComposeArgs
    & docker compose @composeArgs down --remove-orphans
    Write-Success "Stack stopped."
}

# ── Update ────────────────────────────────────────────────────────────────────
function Invoke-Update {
    Write-Info "Pulling latest images..."
    $composeArgs = Get-ComposeArgs
    & docker compose @composeArgs pull
    Write-Info "Restarting services..."
    & docker compose @composeArgs up -d --remove-orphans
    Write-Summary
}

# ── Deploy ────────────────────────────────────────────────────────────────────
function Invoke-Up {
    Test-Prerequisites
    Initialize-Env
    Initialize-Config

    $composeArgs = Get-ComposeArgs
    Write-Info "Starting Umbra stack..."
    & docker compose @composeArgs up -d --remove-orphans

    # Wait for server healthy
    Write-Info "Waiting for server to become healthy (max 60s)..."
    $healthy = $false
    for ($i = 0; $i -lt 12; $i++) {
        Start-Sleep -Seconds 5
        try {
            $status = (docker compose ps --format json server 2>$null | ConvertFrom-Json).Health
            if ($status -eq "healthy") { $healthy = $true; break }
        } catch {}
    }

    if ($healthy) {
        Write-Success "Server is healthy."
    } else {
        Write-Warn "Server health check timed out — check: docker compose logs server"
    }

    Write-Summary
}

function Write-Summary {
    $host = [System.Net.Dns]::GetHostName()
    Write-Host ""
    Write-Host ("─" * 60) -ForegroundColor Green
    Write-Host "  Umbra is running!" -ForegroundColor Green
    Write-Host ("─" * 60) -ForegroundColor Green
    Write-Host ""
    Write-Host "  Tunnel server  ->  tcp://${host}:9000" -ForegroundColor Cyan
    Write-Host "  REST API       ->  http://${host}:8081" -ForegroundColor Cyan
    Write-Host "  Web dashboard  ->  http://${host}:3001" -ForegroundColor Cyan
    Write-Host "  Prometheus     ->  http://${host}:9090" -ForegroundColor Cyan
    Write-Host "  Grafana        ->  http://${host}:3000" -ForegroundColor Cyan
    if ($Tls) {
        Write-Host "  TLS (Caddy)    ->  https://${host}" -ForegroundColor Cyan
    }
    Write-Host ""
    Write-Host "  Logs:   docker compose logs -f"
    Write-Host "  Status: docker compose ps"
    Write-Host "  Stop:   .\scripts\deploy.ps1 -Down"
    Write-Host ""
}

# ── Dispatch ──────────────────────────────────────────────────────────────────
if ($Down)   { Invoke-Down   }
elseif ($Update) { Invoke-Update }
else         { Invoke-Up     }
