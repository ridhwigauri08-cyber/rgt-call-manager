@echo off
title RGT Console - EXE builder
cd /d "%~dp0"

echo ============================================
echo   RGT Call Manager Console - EXE banane wala
echo ============================================
echo.

where python >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python nahi mila. python.org se install karein
  echo         aur "Add Python to PATH" tick karein.
  pause & exit /b 1
)

if not exist ".venv" (
  echo [1/4] Virtual environment bana rahe hain...
  python -m venv .venv
)
call .venv\Scripts\activate.bat

echo [2/4] Packages install ho rahe hain...
python -m pip install --upgrade pip >nul
python -m pip install -r requirements.txt pyinstaller

echo [3/4] EXE bana rahe hain (2-3 minute)...
python -m PyInstaller --noconfirm --clean rgt_console.spec

echo [4/4] Ho gaya.
echo.
if exist "dist\RGT-Call-Manager-Console.exe" (
  echo   EXE ready: dist\RGT-Call-Manager-Console.exe
  echo   Is file ko Desktop par copy kar lein - double click se console khulega.
  explorer dist
) else (
  echo   [ERROR] EXE nahi bana - upar ka error dekhein.
)
echo.
pause
