@echo off
cd /d "%~dp0"
docker compose ps
powershell.exe -NoProfile -NonInteractive -File "./server-status.ps1"
pause
