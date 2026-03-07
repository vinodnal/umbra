# verify-docker-builds.ps1
# Verify all Umbra Docker images build successfully on Windows.
# Run from the repository root.
# Usage: .\scripts\verify-docker-builds.ps1 [-Push] [-Tag 'mytag']

param(
    [switch]$Push,
    [string]$Tag = "local-verify"
)

$ErrorActionPreference = "Stop"

$images = @(
    @{ Dockerfile = "Dockerfile.server"; Image = "umbra-server" },
    @{ Dockerfile = "Dockerfile.client"; Image = "umbra-client" },
    @{ Dockerfile = "Dockerfile.api";    Image = "umbra-api"    },
    @{ Dockerfile = "Dockerfile.web";    Image = "umbra-web"    }
)

$pass = 0
$fail = 0

foreach ($entry in $images) {
    $fullTag = "$($entry.Image):$Tag"
    Write-Host ""
    Write-Host "==> Building $fullTag from $($entry.Dockerfile) ..."

    docker build -f $entry.Dockerfile -t $fullTag .
    if ($LASTEXITCODE -eq 0) {
        Write-Host "    BUILD OK: $fullTag" -ForegroundColor Green
        $pass++
        if ($Push) {
            docker push $fullTag
            if ($LASTEXITCODE -eq 0) {
                Write-Host "    PUSH  OK: $fullTag" -ForegroundColor Green
            } else {
                Write-Host "    PUSH FAIL: $fullTag" -ForegroundColor Red
                $fail++
            }
        }
    } else {
        Write-Host "    BUILD FAIL: $fullTag" -ForegroundColor Red
        $fail++
    }
}

Write-Host ""
Write-Host "=== Docker Build Verification ===" -ForegroundColor Cyan
Write-Host "Results: $pass succeeded, $fail failed"

if ($fail -gt 0) {
    exit 1
}
exit 0
