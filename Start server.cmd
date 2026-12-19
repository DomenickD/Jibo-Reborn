@echo off
cd /d "%~dp0"
docker compose up -d --wait --wait-timeout 90
if errorlevel 1 (
 echo Check Docker Desktop is running with Linux containers and try again.
 pause
 exit /b 1
)
call "Check server.cmd"
