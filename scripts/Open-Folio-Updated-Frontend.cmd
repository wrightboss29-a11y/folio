@echo off
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0Open-Folio-Updated-Frontend.ps1" %*
if errorlevel 1 pause
