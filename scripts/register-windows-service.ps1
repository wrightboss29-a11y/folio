# Registers an at-logon task for the current user. Run after setup, not during development.
param([string]$PythonExe = "", [string]$DataDir = "$PSScriptRoot\..\data")
$ErrorActionPreference = 'Stop'
if (-not $PythonExe) { $PythonExe = (Get-Command python).Source }
$Root = (Resolve-Path "$PSScriptRoot\..").Path
$Arguments = '-m backend.server --data-dir "' + $DataDir + '"'
$Action = New-ScheduledTaskAction -Execute $PythonExe -Argument $Arguments -WorkingDirectory $Root
$Trigger = New-ScheduledTaskTrigger -AtLogOn -User ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name)
$Settings = New-ScheduledTaskSettingsSet -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'Folio Stock Monitor' -Action $Action -Trigger $Trigger -Settings $Settings -Description 'Private stock monitor. Runs at user sign-in; keeps monitoring after desktop windows close.' -Force
Start-ScheduledTask -TaskName 'Folio Stock Monitor'
