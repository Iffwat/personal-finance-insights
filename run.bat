@echo off
rem Personal Finance Insights - one-click launcher for Windows.
rem First run: creates a private Python environment in .venv and installs
rem the requirements. Later runs start the app straight away.
rem Usage: double-click, or "run.bat --setup-only" to install without starting.

setlocal
cd /d "%~dp0"

where py >nul 2>nul
if %errorlevel%==0 (set "PYTHON=py -3") else (set "PYTHON=python")

%PYTHON% --version >nul 2>nul
if errorlevel 1 (
    echo Python 3.11 or newer is required. Install it from https://www.python.org/downloads/
    echo and tick "Add python.exe to PATH" during setup.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo Creating the app's Python environment in .venv ...
    %PYTHON% -m venv .venv
    if errorlevel 1 goto :failed
)

rem Reinstall only when requirements.txt changed since the last install.
fc /b requirements.txt ".venv\installed-requirements.txt" >nul 2>nul
if errorlevel 1 (
    echo Installing requirements, this takes a few minutes the first time ...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto :failed
    copy /y requirements.txt ".venv\installed-requirements.txt" >nul
)

if /i "%~1"=="--setup-only" (
    echo Setup complete.
    exit /b 0
)

echo Starting Personal Finance Insights at http://localhost:8501 ...
echo Close this window to stop the app.
".venv\Scripts\python.exe" -m streamlit run app.py --browser.gatherUsageStats false
exit /b %errorlevel%

:failed
echo.
echo Setup failed. See the messages above.
pause
exit /b 1
