"""Paths and process-level configuration for SwitchOne.

Provider settings (keys, URLs, thresholds) live in the SQLite settings table and
are edited on the Settings page. This module only covers things that must be
known before the database is open, plus the optional .env loader.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import overload

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
MODELS_DIR = ROOT / "models"
STATIC_DIR = ROOT / "app" / "static"

MODEL_PATH = MODELS_DIR / "classifier.joblib"
LABELED_CSV = DATA_DIR / "labeled_prompts.csv"
EVAL_PROMPTS_FILE = DATA_DIR / "eval_prompts.txt"
TRAFFIC_PROMPTS_FILE = DATA_DIR / "sample_traffic.txt"

MAX_PROMPT_CHARS = 20_000


def load_dotenv(path: Path = ROOT / ".env") -> None:
    """Load KEY=VALUE lines from an optional .env file without overriding real env vars."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and value != "":
            os.environ.setdefault(key, value)


load_dotenv()


@overload
def env(name: str, default: str) -> str: ...
@overload
def env(name: str, default: None = None) -> str | None: ...


def env(name: str, default: str | None = None) -> str | None:
    """Read an environment variable, treating blank and unset as "not provided"."""
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    return value.strip()


def db_path() -> Path:
    path = Path(env("SWITCHONE_DB_PATH", "switchone.db"))
    return path if path.is_absolute() else ROOT / path


def seed_on_start() -> bool:
    return env("SWITCHONE_SEED_ON_START", "1") not in {"0", "false", "False", "no"}


def cors_origins() -> list[str]:
    return [o.strip() for o in env("SWITCHONE_CORS_ORIGINS", "").split(",") if o.strip()]


def admin_token() -> str | None:
    return env("SWITCHONE_ADMIN_TOKEN")


def api_token() -> str | None:
    """Token for app.security.check_request_token. Unset means API authentication is off."""
    return env("SWITCHONE_API_TOKEN")


def rate_limit() -> str | None:
    """Raw rate-limit spec such as "60/minute", parsed by app.security.parse_rate_limit."""
    return env("SWITCHONE_RATE_LIMIT")


def trust_proxy() -> bool:
    """Trust X-Forwarded-For for client identity (only behind a proxy you control)."""
    return env("SWITCHONE_TRUST_PROXY", "0") in {"1", "true", "True", "yes"}


def log_level() -> str:
    return env("SWITCHONE_LOG_LEVEL", "INFO").upper()


def on_render() -> bool:
    """Render sets RENDER=true in every service's environment."""
    return env("RENDER") is not None
