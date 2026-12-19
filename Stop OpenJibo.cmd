@echo off
cd /d "%~dp0..\.."
python -I -B work\upstream\OpenJibo\scripts\cloud\launch-published-starter.py --directory "%CD%\work\openjibo-local" --project openjibo-local --port 8099 --stop
if errorlevel 1 pause
