@echo off
cd /d "%~dp0"
start "" "..\..\work\voice\Scripts\pythonw.exe" -B -X utf8 "%~dp0speech_screen.py"
