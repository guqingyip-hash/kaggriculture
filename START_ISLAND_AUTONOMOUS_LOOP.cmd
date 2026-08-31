@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\scripts\start_island_autonomous_loop.ps1" %*
if errorlevel 1 pause
endlocal
