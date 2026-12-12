@echo off
REM ==========================================================================
REM  Einrichtung (Windows) :
REM    Python-Umgebung .venv, Pakete, .env, Tests
REM  Protokoll: setup_log.txt
REM ==========================================================================
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "LOG=setup_log.txt"
echo Setup - %date% %time% > "%LOG%"

echo [1/4] Python suchen ...
set "PY=python"
where py >nul 2>&1
if not errorlevel 1 set "PY=py -3"
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >> "%LOG%" 2>&1
if errorlevel 1 (
  echo FEHLER: Python 3.11 oder neuer wird benoetigt - https://www.python.org
  goto :ende
)

echo [2/4] Virtuelle Umgebung .venv ...
if not exist ".venv\Scripts\python.exe" %PY% -m venv .venv >> "%LOG%" 2>&1
if not exist ".venv\Scripts\python.exe" (
  echo FEHLER: .venv konnte nicht angelegt werden - siehe setup_log.txt
  goto :ende
)
set "VPY=.venv\Scripts\python.exe"

echo [3/4] Pakete installieren - dauert 1-3 Minuten ...
%VPY% -m pip install --upgrade pip >> "%LOG%" 2>&1
%VPY% -m pip install -r requirements.txt >> "%LOG%" 2>&1
if errorlevel 1 (
  echo FEHLER: pip install fehlgeschlagen - siehe setup_log.txt
  goto :ende
)
if not exist ".env" copy ".env.example" ".env" >nul

echo [4/4] Tests ...
%VPY% -m pytest -q >> "%LOG%" 2>&1
if errorlevel 1 (echo Tests: FEHLER - siehe setup_log.txt) else (echo Tests: OK)

echo.
echo Fertig. Starten mit start.bat (oder demo.bat fuer Beispieldaten).
:ende
pause
