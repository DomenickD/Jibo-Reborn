@echo off
cd /d "%~dp0"
docker compose stop
echo Ollama and Windows network settings are unchanged.
pause
