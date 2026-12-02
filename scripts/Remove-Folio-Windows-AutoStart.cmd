@echo off
schtasks.exe /Query /TN "Folio Personal Market Monitor" >nul 2>&1
if not errorlevel 1 schtasks.exe /Delete /TN "Folio Personal Market Monitor" /F >nul 2>&1
del /Q "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Folio Personal Market Monitor.lnk" 2>nul
echo Folio's automatic sign-in startup shortcut is removed. Your saved data stays in place.
pause
