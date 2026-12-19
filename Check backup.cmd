@echo off
cd /d "%~dp0"
python -B -X utf8 check_backup.py
pause
