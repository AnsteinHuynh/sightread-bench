@echo off
setlocal
rem ============================================================
rem  SightRead updater (Windows)
rem  Pulls the latest code and refreshes the venv installation.
rem  Run install.bat first if you have not installed yet.
rem ============================================================
cd /d "%~dp0"

echo === SightRead updater ===
echo.

if not exist venv\Scripts\activate.bat (
    echo [X] No venv\ found in this folder.
    echo     Run install.bat first, then update.bat.
    goto :fail
)
where git >nul 2>nul
if errorlevel 1 (
    echo [X] git not found on PATH.
    echo     If you installed from a ZIP download, there is nothing to update
    echo     via git - just download the ZIP again and unpack it over this folder.
    goto :fail
)

echo [1/3] Pulling latest code ...
git pull --ff-only
if errorlevel 1 (
    echo [X] git pull failed - you may have local edits or no internet.
    echo     Commit or discard your local changes, then run update.bat again.
    goto :fail
)
echo.

echo [2/3] Refreshing the installation ...
call venv\Scripts\activate.bat
python -m pip install --quiet --upgrade pip
python -m pip install --quiet -e .
if errorlevel 1 goto :fail
echo.

echo [3/3] Verifying ...
sightread --version
if errorlevel 1 goto :fail

echo.
echo === Updated! ===============================================
echo.
echo Code pulled and venv refreshed. Nothing else to do.
echo.
goto :end

:fail
echo.
echo [X] Update failed - read the messages above.

:end
rem Pause only when launched by double-click, so the window
rem does not vanish before the messages can be read.
set LAUNCH=%cmdcmdline:"=%
echo %LAUNCH% | findstr /i /c:"%~nx0" >nul && pause
endlocal
