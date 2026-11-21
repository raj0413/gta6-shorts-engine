# PowerShell script to register daily autonomous shorts scheduler in Windows Task Scheduler
$TaskName = "GTA6_Shorts_Daily_Publisher"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ActionScript = Join-Path $ScriptDir "run_daily_automation.bat"

Write-Host "Registering Windows Scheduled Task: $TaskName..." -ForegroundColor Cyan

$Action = New-ScheduledTaskAction -Execute $ActionScript
$Trigger = New-ScheduledTaskTrigger -Daily -At "08:30AM"
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Description "Autonomous GTA 6 Shorts Daily Engine (Uploads & Anti-Copyright Safety Audit)" -Force

Write-Host "✅ Task '$TaskName' registered successfully to run every day at 08:30 AM IST!" -ForegroundColor Green
