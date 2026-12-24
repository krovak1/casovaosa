@echo off
rem Spusti Casovou osu primo z teto slozky, bez instalace. Potreba je jen Python 3.10+.
setlocal
cd /d "%~dp0"
where python >nul 2>&1 || ( echo Chybi Python. Nainstalujte ho: winget install Python.Python.3.13 & pause & exit /b 1 )
if not exist .venv\Scripts\pythonw.exe python -m venv .venv || ( pause & exit /b 1 )
.venv\Scripts\python -c "import PyQt6.QtWebEngineWidgets" >nul 2>&1 || .venv\Scripts\python -m pip install PyQt6 PyQt6-WebEngine || ( pause & exit /b 1 )
start "" .venv\Scripts\pythonw.exe casova-osa.py
