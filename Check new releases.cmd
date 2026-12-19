@echo off
cd /d "%~dp0"
python.exe -B -X utf8 lab_checks.py --refresh
if errorlevel 2 (
  echo The release differs from the baseline. Review the report before making any changes.
) else if errorlevel 1 (
  echo Check could not be completed. Inspect the messages above.
) else (
  echo Server baseline checks completed. Physical enrollment remains unverified.
)
pause
