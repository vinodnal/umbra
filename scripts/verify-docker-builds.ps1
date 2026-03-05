# scripts/verify-docker-builds.ps1
#
# PowerShell equivalent of verify-docker-builds.sh for Windows development.
# Verifies that all Umbra Dockerfiles can be built successfully.
#
# Usage:
#   .\scripts\verify-docker-builds.ps1 [-NoCache] [-Keep]
#
# Parameters:
#   -NoCache   Pass --no-cache to every docker build
#   -Keep      Keep test images instead of removing them after build

param(
    [switch]$NoCache,
    [switch]$Keep
)

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot

# ── Image definitions ──────────────────────────────────────────────────────────
$Images = @(
    @{ File = "Dockerfile.api";    Tag = "umbra-verify-api"    }
    @{ File = "Dockerfile.server"; Tag = "umbra-verify-server" }
    @{ File = "Dockerfile.client"; Tag = "umbra-verify-client" }
    @{ File = "Dockerfile.web";    Tag = "umbra-verify-web"    }
)

$Passed      = 0
$Failed      = 0
$FailedFiles = @()

# ── Build loop ─────────────────────────────────────────────────────────────────
Push-Location $RepoRoot
try {
    foreach ($img in $Images) {
        $dockerfile = $img.File
        $tag        = $img.Tag

        Write-Host ""
        Write-Host ("─" * 60)
        Write-Host "  Building  $dockerfile  →  $tag"
        Write-Host ("─" * 60)

        $buildArgs = @("build", "-f", $dockerfile, "-t", $tag)
        if ($NoCache) { $buildArgs += "--no-cache" }
        $buildArgs += "."

        & docker @buildArgs
        if ($LASTEXITCODE -eq 0) {
            Write-Host "  ✅  $dockerfile  PASSED" -ForegroundColor Green
            $Passed++

            if (-not $Keep) {
                & docker rmi $tag 2>$null | Out-Null
            }
        } else {
            Write-Host "  ❌  $dockerfile  FAILED" -ForegroundColor Red
            $Failed++
            $FailedFiles += $dockerfile
        }
    }
} finally {
    Pop-Location
}

# ── Summary ────────────────────────────────────────────────────────────────────
Write-Host ""
Write-Host ("─" * 60)
Write-Host "  Results: $Passed passed, $Failed failed"

if ($FailedFiles.Count -gt 0) {
    Write-Host "  Failed images:" -ForegroundColor Red
    foreach ($file in $FailedFiles) {
        Write-Host "    • $file" -ForegroundColor Red
    }
    Write-Host ("─" * 60)
    exit 1
}

Write-Host "  All Docker images built successfully." -ForegroundColor Green
Write-Host ("─" * 60)
exit 0
