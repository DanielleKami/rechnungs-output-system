@echo off
REM ==========================================================================
REM  Doppelklick = Vorfuehr-Modus fuers Bewerbungsgespraech:
REM    - eigene Datenbank demo.db und eigener Ordner output\demo
REM      (deine echte rechnungen.db bleibt unberuehrt)
REM    - wird bei jedem Start NEU befuellt: 7 Belege in allen Zustaenden
REM      (bezahlt, versendet DE/EN/FR, XRechnung, storniert + Stornorechnung, Entwurf, Fehler)
REM    - Server auf Port 8001, damit er neben start.bat (Port 8000) laufen kann
REM  Beenden: die schwarzen Fenster schliessen.
REM ==========================================================================
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "VPY=.venv\Scripts\python.exe"
set "PORT=8001"
REM Diese beiden Werte gelten nur fuer dieses Fenster und die daraus gestarteten Fenster:
set "DATABASE_URL=sqlite:///./demo.db"
set "OUTPUT_DIR=output/demo"

if not exist "%VPY%" (
  echo Die Python-Umgebung .venv fehlt. Bitte zuerst setup.bat ausfuehren.
  pause
  exit /b 1
)
if not exist ".env" copy ".env.example" ".env" >nul

%VPY% -m scripts.bereit offen %PORT%
if not errorlevel 1 (
  echo Auf Port %PORT% laeuft schon ein Demo-Server. Bitte dessen Fenster schliessen und neu starten.
  pause
  exit /b 1
)

echo [1/3] Demo-Daten zuruecksetzen ...
if exist "demo.db" del /q "demo.db"
if exist "output\demo" rmdir /s /q "output\demo"

%VPY% -m scripts.bereit offen 1025
if errorlevel 1 start "Test-Briefkasten - Fenster offen lassen" cmd /k "%VPY% -m scripts.mailcatcher"

echo [2/3] Demo-Belege erzeugen (dauert ca. 10 Sekunden) ...
%VPY% -m scripts.demo_daten
if errorlevel 1 (
  echo Fehler beim Erzeugen der Demo-Daten - siehe Meldung oben.
  pause
  exit /b 1
)

echo [3/3] Server starten ...
start "Demo-Server Port %PORT% - Fenster offen lassen" cmd /k "%VPY% -m uvicorn app.main:app --port %PORT%"
%VPY% -m scripts.bereit warte %PORT%
if errorlevel 1 (
  echo Der Server antwortet nicht. Bitte die Meldung im Fenster Demo-Server lesen.
  pause
  exit /b 1
)
start "" http://127.0.0.1:%PORT%/ui
echo.
echo   Demo-Uebersicht:  http://127.0.0.1:%PORT%/ui
echo   PDFs und XML:     output\demo
echo   Mails:            output\mails
timeout /t 10 >nul
