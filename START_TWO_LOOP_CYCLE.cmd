@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\scripts\start_two_loop_cycle.ps1"
if errorlevel 1 pause
endlocal
