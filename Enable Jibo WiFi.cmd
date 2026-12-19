@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -Command "$p=Start-Process powershell.exe -Verb RunAs -WindowStyle Hidden -ArgumentList ('-NoProfile -NonInteractive -File '+[char]34+(Resolve-Path './enable-wifi.ps1').Path+[char]34) -PassThru -Wait;exit $p.ExitCode"
if errorlevel 1 echo Could not add the forward. Check the current network, permissions and existing rules.
call "Check server.cmd"
