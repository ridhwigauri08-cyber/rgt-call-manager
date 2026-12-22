@echo off
setlocal EnableDelayedExpansion
title RGT Console - EXE builder
cd /d "%~dp0"

echo ============================================
echo   RGT Call Manager Console - EXE builder
echo ============================================
echo.

set "PY="
call :find_python
if not defined PY (
  echo [1/5] Python nahi mila - install kar rahe hain...
  call :install_python
  call :find_python
)
if not defined PY (
  echo.
  echo [ERROR] Python install nahi ho paya.
  echo         Manual: https://www.python.org/downloads/windows/
  echo         Install karte waqt "Add python.exe to PATH" tick karein.
  pause & exit /b 1
)

echo [2/5] Python mila: !PY!
if not exist ".venv" (
  echo [3/5] Virtual environment bana rahe hain...
  "!PY!" -m venv .venv
) else (
  echo [3/5] Purana venv mila - use kar rahe hain
)
call .venv\Scripts\activate.bat

echo [4/5] Packages install ho rahe hain (thoda time lagega)...
python -m pip install --upgrade pip >nul
python -m pip install -r requirements.txt pyinstaller
if errorlevel 1 (
  echo [ERROR] Package install fail hua - internet check karein.
  pause & exit /b 1
)

echo [5/6] EXE bana rahe hain (2-3 minute)...
python -m PyInstaller --noconfirm --clean rgt_console.spec

echo [6/6] DEBUG exe bhi bana rahe hain (error dekhne ke liye)...
python -m PyInstaller --noconfirm --clean --console --onefile ^
  --add-data "static;static" --name RGT-Call-Manager-Console-DEBUG app.py

echo.
if exist "dist\RGT-Call-Manager-Console.exe" (
  echo   EXE ready: dist\RGT-Call-Manager-Console.exe
  echo   Agar yeh na chale to yeh chalayein (error dikhega):
  echo     dist\RGT-Call-Manager-Console-DEBUG.exe
  explorer dist
) else (
  echo   [ERROR] EXE nahi bana - upar ka error dekhein.
  echo   Log: %LOCALAPPDATA%\RGTConsole\console.log
)
echo.
pause
exit /b 0

:: ---------------------------------------------------------------- helpers
:find_python
rem py launcher pehle, phir python, phir common install paths
where py >nul 2>nul && (
  for /f "delims=" %%i in ('py -3 -c "import sys;print(sys.executable)" 2^>nul') do set "PY=%%i"
)
if not defined PY (
  where python >nul 2>nul && (
    for /f "delims=" %%i in ('python -c "import sys;print(sys.executable)" 2^>nul') do set "PY=%%i"
  )
)
if not defined PY (
  for %%p in (
    "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python310\python.exe"
    "%ProgramFiles%\Python312\python.exe"
    "%ProgramFiles%\Python311\python.exe"
  ) do if exist %%p set "PY=%%~p"
)
exit /b 0

:install_python
where winget >nul 2>nul
if not errorlevel 1 (
  echo       winget se Python 3.12 install ho raha hai...
  winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements --silent
  if not errorlevel 1 (
    rem PATH isi window me refresh karein
    set "PATH=%LOCALAPPDATA%\Programs\Python\Python312;%LOCALAPPDATA%\Programs\Python\Python312\Scripts;%PATH%"
    timeout /t 3 >nul
    exit /b 0
  )
)
echo       winget se nahi hua - installer download kar rahe hain...
set "INSTALLER=%TEMP%\python-installer.exe"
powershell -NoProfile -Command "try{Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.12.7/python-3.12.7-amd64.exe' -OutFile '%INSTALLER%' -UseBasicParsing}catch{exit 1}"
if exist "%INSTALLER%" (
  echo       Silent install chalu...
  "%INSTALLER%" /quiet InstallAllUsers=0 PrependPath=1 Include_tcltk=1 Include_pip=1
  timeout /t 5 >nul
  set "PATH=%LOCALAPPDATA%\Programs\Python\Python312;%LOCALAPPDATA%\Programs\Python\Python312\Scripts;%PATH%"
)
exit /b 0
