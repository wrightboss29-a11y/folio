@echo off
setlocal EnableExtensions
if /I "%~1"=="--remove-autostart" (
  schtasks.exe /Delete /TN "Folio Personal Market Monitor" /F
  exit /b %ERRORLEVEL%
)
if /I "%~1"=="--background" (
  powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%~dp0Open-Folio-Windows.ps1" -NoBrowser -SkipAutoStartSetup
) else (
  powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0Open-Folio-Windows.ps1" -SkipAutoStartSetup
)
exit /b %ERRORLEVEL%
