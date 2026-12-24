@echo off
rem Casova osa - sestaveni pro Windows: dist\CasovaOsa-X.Y.Z-portable.zip a dist\CasovaOsa-X.Y.Z-setup.exe
rem Potreba: Python 3.10+ (python.org) a NSIS pro instalator (winget install NSIS.NSIS).
setlocal
cd /d "%~dp0"
where python >nul 2>&1 || ( echo Chybi Python: winget install Python.Python.3.13 & exit /b 1 )
python -c "import PyQt6.QtWebEngineCore,PyInstaller" >nul 2>&1 || python -m pip install PyQt6 PyQt6-WebEngine pyinstaller || exit /b 1
for /f %%v in ('python -c "import re;print(re.search('VERSION = .([0-9.]+)',open('casova_osa_app/config.py',encoding='utf-8').read())[1])"') do set VER=%%v
if "%VER%"=="" ( echo Nelze precist verzi & exit /b 1 )
echo == Casova osa %VER%
if exist build rmdir /s /q build
if exist dist\CasovaOsa rmdir /s /q dist\CasovaOsa
python -m PyInstaller --noconfirm --clean --windowed --name CasovaOsa --icon packaging\windows\casova-osa.ico --add-data "casova_osa_app\web;casova_osa_app\web" --hidden-import PyQt6.QtSvg casova-osa.py || exit /b 1
copy /y LICENSE dist\CasovaOsa\LICENSE.txt >nul
python -c "import shutil;shutil.make_archive(r'dist\CasovaOsa-%VER%-portable','zip','dist','CasovaOsa')" || exit /b 1
echo OK dist\CasovaOsa-%VER%-portable.zip
set NSIS=
for %%p in ("%ProgramFiles(x86)%\NSIS\makensis.exe" "%ProgramFiles%\NSIS\makensis.exe") do if exist %%p set NSIS=%%p
if not defined NSIS ( echo NSIS neni nainstalovany - instalator se nesestavil ^(winget install NSIS.NSIS^). & exit /b 0 )
%NSIS% /V2 /INPUTCHARSET UTF8 /DVER=%VER% "/DSRC=%CD%\dist\CasovaOsa" "/DOUT=%CD%\dist\CasovaOsa-%VER%-setup.exe" packaging\windows\casova-osa.nsi || exit /b 1
echo OK dist\CasovaOsa-%VER%-setup.exe
endlocal
