@echo off
cd /d "%~dp0..\.."
docker desktop start
if errorlevel 1 goto fail
python -I -B work\upstream\OpenJibo\scripts\cloud\launch-published-starter.py --directory "%CD%\work\openjibo-local" --project openjibo-local --port 8099 --resume
if not errorlevel 1 exit /b 0
:fail
echo Check Docker Desktop, then retry. Your data is still in place.
pause
