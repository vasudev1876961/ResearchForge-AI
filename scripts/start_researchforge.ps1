$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
$dist = Join-Path (Get-Location) "frontend\dist\index.html"
if (-not (Test-Path $dist)) {
    Write-Host "Building React production bundle..." -ForegroundColor Cyan
    Push-Location frontend
    npm run build
    Pop-Location
}
Write-Host "Starting ResearchForge AI (FastAPI + React) on http://127.0.0.1:8000 (API docs: /docs)..." -ForegroundColor Cyan
uv run python scripts/launch_platform.py --host 127.0.0.1 --port 8000
