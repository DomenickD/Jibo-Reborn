@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -File ".\jibo-chat-log.ps1"
if errorlevel 1 pause
