$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
Write-Host "Starting ResearchForge AI Platform on http://127.0.0.1:8000 ..." -ForegroundColor Cyan
uv run python scripts/launch_platform.py --host 127.0.0.1 --port 8000
