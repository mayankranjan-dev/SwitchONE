@echo off
REM SwitchOne one-command start for Windows.
REM Creates .venv, installs pinned requirements, trains the classifier if missing,
REM then serves the app on http://localhost:8000
setlocal EnableDelayedExpansion
cd /d "%~dp0"

set "PY="
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m pip --version >nul 2>&1 && goto :have_venv
  echo [SwitchOne] The existing .venv is incomplete; recreating it ...
  rmdir /s /q .venv
)

REM Find a Python 3.11+ interpreter: prefer the py launcher, then python on PATH.
for %%V in (3.11 3.12 3.13) do (
  if not defined PY (
    py -%%V -c "import sys" >nul 2>&1 && set "PY=py -%%V"
  )
)
if not defined PY (
  python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1 && set "PY=python"
)
if not defined PY (
  echo [SwitchOne] Python 3.11 or newer was not found. Install it from https://www.python.org/downloads/ and run this script again.
  exit /b 1
)

echo [SwitchOne] Creating virtual environment with !PY! ...
!PY! -m venv .venv
if errorlevel 1 (
  echo [SwitchOne] Could not create the virtual environment.
  exit /b 1
)

:have_venv
set "VPY=.venv\Scripts\python.exe"

echo [SwitchOne] Installing requirements ...
"%VPY%" -m pip install --disable-pip-version-check -q --timeout 60 --retries 8 -r requirements.txt
if errorlevel 1 (
  echo [SwitchOne] Install hit a network problem; retrying once ...
  "%VPY%" -m pip install --disable-pip-version-check -q --timeout 90 --retries 10 -r requirements.txt
)
if errorlevel 1 (
  echo [SwitchOne] Installing requirements failed. Check your internet connection for the first install, then run this script again.
  exit /b 1
)

if not exist "models\classifier.joblib" (
  echo [SwitchOne] Training the routing classifier ...
  "%VPY%" scripts\train_classifier.py
  if errorlevel 1 (
    echo [SwitchOne] Training the classifier failed.
    exit /b 1
  )
)

if not defined SWITCHONE_HOST set "SWITCHONE_HOST=127.0.0.1"
if not defined SWITCHONE_PORT set "SWITCHONE_PORT=8000"

echo [SwitchOne] Starting on http://localhost:%SWITCHONE_PORT%  (Ctrl+C to stop)
"%VPY%" -m uvicorn app.main:app --host %SWITCHONE_HOST% --port %SWITCHONE_PORT% --log-level warning
endlocal
