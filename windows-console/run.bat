@echo off
title RGT Call Manager Console
cd /d "%~dp0"

if not exist ".venv" (
  echo Pehli baar setup ho raha hai...
  python -m venv .venv
  call .venv\Scripts\activate.bat
  python -m pip install --upgrade pip >nul
  python -m pip install -r requirements.txt
) else (
  call .venv\Scripts\activate.bat
)

echo.
echo  RGT Call Manager Console start ho raha hai...
echo  Browser khud khul jayega: http://127.0.0.1:8770
echo  Band karne ke liye is window me Ctrl+C dabayein.
echo.
python app.py
pause
