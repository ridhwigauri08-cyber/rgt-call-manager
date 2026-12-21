@echo off
title RGT Console - DEBUG build (error dikhega)
cd /d "%~dp0"
echo DEBUG build: black window khulegi jisme asli error dikhega.
echo Isse pata chalega ki exe kyun crash ho raha tha.
echo.

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY ( where python >nul 2>nul && set "PY=python" )
if not defined PY (
  echo Python nahi mila - pehle build-exe.bat chalayein (wo install karta hai).
  pause & exit /b 1
)

if not exist ".venv" %PY% -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install -r requirements.txt pyinstaller >nul

python -m PyInstaller --noconfirm --clean --console --onefile ^
  --add-data "static;static" --name RGT-Call-Manager-Console-DEBUG app.py

echo.
echo Ready: dist\RGT-Call-Manager-Console-DEBUG.exe
echo Isko CMD se chalayein:  dist\RGT-Call-Manager-Console-DEBUG.exe
echo Jo error aaye, wahi mujhe bhej dein.
pause
