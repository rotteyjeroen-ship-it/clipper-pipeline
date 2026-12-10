@echo off
rem install_uploader.cmd: installs pc_uploader.py on the clipper PC and schedules it every 5 minutes.
rem Double-click it (no admin needed). Put it next to pc_uploader.py, or it downloads that from GitHub.
setlocal
set "DEST=C:\Users\clipper\Clipper\uploader"
set "SECRETS=C:\Users\clipper\clipper-secrets"
if not exist "%DEST%\outbox" mkdir "%DEST%\outbox"
if not exist "%SECRETS%" mkdir "%SECRETS%"

if exist "%~dp0pc_uploader.py" (
  if /I not "%~dp0"=="%DEST%\" copy /Y "%~dp0pc_uploader.py" "%DEST%\pc_uploader.py" >nul
) else (
  echo Downloading pc_uploader.py from GitHub...
  curl -sfL -o "%DEST%\pc_uploader.py" https://raw.githubusercontent.com/rotteyjeroen-ship-it/clipper-pipeline/main/scripts/pc_uploader.py
)
if not exist "%DEST%\pc_uploader.py" ( echo pc_uploader.py is missing. & pause & exit /b 1 )

rem Find Python: pythonw.exe runs without a console window popping up every 5 minutes.
set "PY="
for /f "delims=" %%P in ('py -3 -c "import sys;print(sys.executable)" 2^>nul') do set "PY=%%P"
if not defined PY for /f "delims=" %%P in ('python -c "import sys;print(sys.executable)" 2^>nul') do set "PY=%%P"
if not defined PY ( echo Could not find Python. Is it installed? & pause & exit /b 1 )
set "PYW=%PY:python.exe=pythonw.exe%"
if not exist "%PYW%" set "PYW=%PY%"
echo Python: %PYW%

schtasks /Create /F /TN "Clipper uploader" /SC MINUTE /MO 5 /TR "\"%PYW%\" \"%DEST%\pc_uploader.py\"" >nul
if errorlevel 1 ( echo Creating the scheduled task failed. & pause & exit /b 1 )
echo Scheduled task "Clipper uploader" created: every 5 minutes while clipper is logged in.
echo.
echo Token check (no posting):
"%PY%" "%DEST%\pc_uploader.py" --check
echo.
echo Secrets folder: %SECRETS%  (ig_tokens.json, fb_page_tokens.json, gh_token.txt)
echo Log: %DEST%\uploader.log
pause
