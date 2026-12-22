@echo off
cd /d "%~dp0backend"
"%LOCALAPPDATA%\cs-analyzer\venv\Scripts\python.exe" -m cs_analyzer %*
if errorlevel 1 pause
