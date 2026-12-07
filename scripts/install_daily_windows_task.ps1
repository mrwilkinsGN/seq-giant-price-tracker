# Registers a daily 6:00 AM Windows Scheduled Task on this PC to refresh public\data\bikes.json
$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$ScriptPath  = Join-Path $ProjectRoot "scripts\fetch_prices.py"
$PythonExe   = (Get-Command python).Source

$Action   = New-ScheduledTaskAction -Execute $PythonExe -Argument "`"$ScriptPath`"" -WorkingDirectory $ProjectRoot
$Trigger  = New-ScheduledTaskTrigger -Daily -At "6:00AM"
$Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

Register-ScheduledTask `
  -TaskName "GiantNoosa_SEQ_DailyPriceSync" `
  -Description "Fetches daily Giant & Liv bike prices and RRP discounts across all 8 SEQ Giant dealers." `
  -Action $Action `
  -Trigger $Trigger `
  -Settings $Settings `
  -Force

Write-Host "Registered daily 6:00 AM task 'GiantNoosa_SEQ_DailyPriceSync' successfully!" -ForegroundColor Green
