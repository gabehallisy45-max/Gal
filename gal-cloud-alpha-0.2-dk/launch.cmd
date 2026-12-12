@echo off
setlocal
cd /d "%~dp0"
if not exist "%~dp0.venv\Scripts\python.exe" goto launcher
"%~dp0.venv\Scripts\python.exe" -u "%~dp0engine.py"
exit /b %errorlevel%
:launcher
where py.exe >nul 2>nul
if errorlevel 1 goto python
py -3 -u "%~dp0engine.py"
exit /b %errorlevel%
:python
python -u "%~dp0engine.py"
exit /b %errorlevel%
