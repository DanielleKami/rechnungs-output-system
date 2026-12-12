@echo off
REM ==========================================================================
REM 
REM    1. Test-Briefkasten  (faengt Mails ab, legt sie in output\mails ab)
REM    2. Server            (FastAPI auf http://127.0.0.1:8000)
REM    3. Browser           (Rechnungsuebersicht /ui)
REM  Beenden: die beiden schwarzen Fenster schliessen.
REM 
REM ==========================================================================
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "VPY=.venv\Scripts\python.exe"
set "PORT=8000"

if not exist "%VPY%" (
  echo Die Python-Umgebung .venv fehlt. Bitte zuerst setup.bat ausfuehren.
  pause
  exit /b 1
)
if not exist ".env" (
  copy ".env.example" ".env" >nul
  echo .env wurde aus .env.example angelegt.
)

%VPY% -m scripts.bereit offen 1025
if errorlevel 1 (
  start "Test-Briefkasten - Fenster offen lassen" cmd /k "%VPY% -m scripts.mailcatcher"
) else (
  echo Test-Briefkasten laeuft schon.
)

%VPY% -m scripts.bereit offen %PORT%
if errorlevel 1 (
  start "Rechnungssystem-Server - Fenster offen lassen" cmd /k "%VPY% -m uvicorn app.main:app --port %PORT%"
) else (
  echo Server laeuft schon.
)

echo Warte auf den Server ...
%VPY% -m scripts.bereit warte %PORT%
if errorlevel 1 (
  echo Der Server antwortet nicht. Bitte die Meldung im Fenster Rechnungssystem-Server lesen.
  pause
  exit /b 1
)

start "" http://127.0.0.1:%PORT%/ui
echo.
echo   Uebersicht:  http://127.0.0.1:%PORT%/ui
echo   Swagger:     http://127.0.0.1:%PORT%/docs
echo   Mails:       Ordner output\mails
echo.
echo Beenden: die beiden schwarzen Fenster schliessen.
timeout /t 10 >nul
