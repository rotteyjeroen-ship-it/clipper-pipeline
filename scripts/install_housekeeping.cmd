@echo off
rem install_housekeeping.cmd (batch 12, 14 Dec 2026): installs pc_housekeeping.py on the clipper PC and runs it
rem daily at 09:30 (before the Clipping HQ check). Double-click it (no admin needed).
setlocal
set "DEST=C:\Users\clipper\Clipper\housekeeping"
set "SECRETS=C:\Users\clipper\clipper-secrets"
if not exist "%DEST%" mkdir "%DEST%"
if not exist "%SECRETS%" mkdir "%SECRETS%"

if exist "%~dp0pc_housekeeping.py" (
  if /I not "%~dp0"=="%DEST%\" copy /Y "%~dp0pc_housekeeping.py" "%DEST%\pc_housekeeping.py" >nul
) else (
  echo Downloading pc_housekeeping.py from GitHub...
  curl -sfL -o "%DEST%\pc_housekeeping.py" https://raw.githubusercontent.com/rotteyjeroen-ship-it/clipper-pipeline/main/scripts/pc_housekeeping.py
)
if not exist "%DEST%\pc_housekeeping.py" ( echo pc_housekeeping.py is missing. & pause & exit /b 1 )

set "PY="
for /f "delims=" %%P in ('py -3 -c "import sys;print(sys.executable)" 2^>nul') do set "PY=%%P"
if not defined PY for /f "delims=" %%P in ('python -c "import sys;print(sys.executable)" 2^>nul') do set "PY=%%P"
if not defined PY ( echo Could not find Python. Is it installed? & pause & exit /b 1 )
set "PYW=%PY:python.exe=pythonw.exe%"
if not exist "%PYW%" set "PYW=%PY%"

schtasks /Create /F /TN "Clipper housekeeping" /SC DAILY /ST 09:30 /TR "\"%PYW%\" \"%DEST%\pc_housekeeping.py\"" >nul
if errorlevel 1 ( echo Creating the scheduled task failed. & pause & exit /b 1 )
echo Scheduled task "Clipper housekeeping" created: daily 09:30.
echo.
echo One-time: sign in to Content Rewards in the window that opens now, then close that window.
"%PY%" "%DEST%\pc_housekeeping.py" --login
echo.
echo Test run (deletes nothing):
"%PY%" "%DEST%\pc_housekeeping.py" --dry-run
echo.
echo Result: %DEST%\latest.md
pause
