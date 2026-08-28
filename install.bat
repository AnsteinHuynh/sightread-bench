@echo off
setlocal
rem ============================================================
rem  SightRead automatic installer (Windows)
rem  Creates an isolated Python environment in venv\ inside this
rem  folder and installs SightRead into it. Nothing outside this
rem  folder is installed or modified.
rem ============================================================
cd /d "%~dp0"

echo === SightRead installer ===
echo.

rem --- 1/4 Find a usable Python ---
where python >nul 2>nul
if errorlevel 1 (
    echo [X] Python was not found on PATH.
    echo     Install Python 3.11 or newer from https://www.python.org/downloads/
    echo     and tick "Add python.exe to PATH" during setup, then run this file again.
    goto :fail
)
set PYVER=
for /f "tokens=*" %%i in ('python -c "import sys; print(sys.version.split()[0])" 2^>nul') do set PYVER=%%i
if not defined PYVER (
    echo [X] Python is on PATH but not usable - this is usually the Microsoft
    echo     Store placeholder. Install Python 3.11+ from https://www.python.org/downloads/
    echo     and tick "Add python.exe to PATH" during setup, then run this file again.
    goto :fail
)
echo [1/4] Found Python %PYVER% - needs 3.11+
echo.

rem --- 2/4 Create the isolated environment ---
if not exist venv (
    echo [2/4] Creating isolated environment in venv\ ...
    python -m venv venv
    if errorlevel 1 goto :fail
) else (
    echo [2/4] Reusing existing venv\
)
call venv\Scripts\activate.bat
echo.

rem --- 3/4 Install ---
echo [3/4] Installing SightRead - downloads a few small packages only ...
python -m pip install --quiet --upgrade pip
python -m pip install --quiet -e .
if errorlevel 1 goto :fail
echo.

rem --- 4/4 Verify ---
echo [4/4] Verifying ...
sightread --version
if errorlevel 1 goto :fail

echo.
echo === Done! ==================================================
echo.
echo SightRead is installed inside venv\ - nothing else on your
echo system was changed. To use it, open a terminal in this
echo folder and run:
echo.
echo     venv\Scripts\activate
echo     sightread check --pack packs\mahjong
echo.
echo On a fresh clone you will see a note that screenshots are
echo missing - that is normal, they are never distributed.
echo See README.md, section "Your first command".
echo.
goto :end

:fail
echo.
echo [X] Installation failed - read the messages above.
echo     Manual steps are in README.md, section "Manual installation".

:end
rem Pause only when launched by double-click, so the window
rem does not vanish before the messages can be read.
set LAUNCH=%cmdcmdline:"=%
echo %LAUNCH% | findstr /i /c:"%~nx0" >nul && pause
endlocal
