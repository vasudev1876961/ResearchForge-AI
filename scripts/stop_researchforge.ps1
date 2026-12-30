Get-CimInstance Win32_Process -Filter "CommandLine LIKE '%launch_platform.py%'" | ForEach-Object {
    Stop-Process -Id $_.ProcessId -Force
    Write-Host "Stopped ResearchForge AI Platform (PID $($_.ProcessId))" -ForegroundColor Yellow
}
