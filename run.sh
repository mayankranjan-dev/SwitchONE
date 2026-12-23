#!/usr/bin/env bash
# SwitchOne one-command start for macOS / Linux.
# Creates .venv, installs pinned requirements, trains the classifier if missing,
# then serves the app on http://localhost:8000
set -euo pipefail
cd "$(dirname "$0")"

venv_ok() {
  [ -x ".venv/bin/python" ] && ".venv/bin/python" -m pip --version >/dev/null 2>&1
}

if ! venv_ok; then
  rm -rf .venv
  PY=""
  for candidate in python3.11 python3.12 python3.13 python3 python; do
    if command -v "$candidate" >/dev/null 2>&1; then
      if "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1; then
        PY="$candidate"
        break
      fi
    fi
  done
  if [ -z "$PY" ]; then
    echo "[SwitchOne] Python 3.11 or newer was not found. Install it from https://www.python.org/downloads/ and run this script again." >&2
    exit 1
  fi
  echo "[SwitchOne] Creating virtual environment with $PY ..."
  if ! "$PY" -m venv .venv >/dev/null 2>&1; then
    # Debian/Ubuntu ship Python without ensurepip unless python3-venv is installed.
    # Create the venv without pip and bootstrap pip with the official PyPA installer.
    echo "[SwitchOne] ensurepip is not available; bootstrapping pip from https://bootstrap.pypa.io/get-pip.py ..."
    rm -rf .venv
    "$PY" -m venv --without-pip .venv
    .venv/bin/python -c "import urllib.request; urllib.request.urlretrieve('https://bootstrap.pypa.io/get-pip.py', '.venv/get-pip.py')"
    .venv/bin/python .venv/get-pip.py -q --disable-pip-version-check
    rm -f .venv/get-pip.py
  fi
fi

VPY=".venv/bin/python"

echo "[SwitchOne] Installing requirements ..."
if ! "$VPY" -m pip install --disable-pip-version-check -q --timeout 60 --retries 8 -r requirements.txt; then
  echo "[SwitchOne] Install hit a network problem; retrying once ..."
  if ! "$VPY" -m pip install --disable-pip-version-check -q --timeout 90 --retries 10 -r requirements.txt; then
    echo "[SwitchOne] Installing requirements failed. Check your internet connection for the first install, then run this script again." >&2
    exit 1
  fi
fi

if [ ! -f "models/classifier.joblib" ]; then
  echo "[SwitchOne] Training the routing classifier ..."
  "$VPY" scripts/train_classifier.py
fi

HOST="${SWITCHONE_HOST:-127.0.0.1}"
PORT="${SWITCHONE_PORT:-8000}"

echo "[SwitchOne] Starting on http://localhost:${PORT}  (Ctrl+C to stop)"
exec "$VPY" -m uvicorn app.main:app --host "$HOST" --port "$PORT" --log-level warning
