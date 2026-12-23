"""Settings stored in SQLite, with masking for API keys.

Precedence: value saved on the Settings page (SQLite) > SWITCHONE_* environment
variable (optionally from .env) > built-in default.

Keys are stored locally in plain text. They are never returned unmasked by the
API and never written to logs (only the names of changed fields are logged).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, fields
from typing import Any

from app import config, db
from app.logging_setup import forget_secret, get_logger, log_event, register_secret
from app.prices import DEFAULT_PREMIUM_PRICE

log = get_logger("settings")

SECRET_FIELDS = {"gemini_api_key", "premium_api_key"}
PREMIUM_FAMILIES = ("openai", "anthropic")
PREMIUM_DEFAULT_BASE_URL = {
    "openai": "https://api.openai.com/v1",
    "anthropic": "https://api.anthropic.com/v1",
}


@dataclass(frozen=True)
class Settings:
    ollama_url: str
    ollama_model: str
    gemini_api_key: str
    gemini_model: str
    premium_provider: str
    premium_base_url: str
    premium_model: str
    premium_api_key: str
    request_timeout_s: float
    low_confidence_threshold: float
    min_answer_chars: int
    premium_price_in: float
    premium_price_out: float

    def premium_base(self) -> str:
        return (self.premium_base_url or PREMIUM_DEFAULT_BASE_URL.get(self.premium_provider, "")).rstrip("/")


# name -> (type converter, default, environment variable)
_SPEC: dict[str, tuple[Callable[[str], Any], Any, str]] = {
    "ollama_url": (str, "http://localhost:11434", "SWITCHONE_OLLAMA_URL"),
    "ollama_model": (str, "llama3.2:1b", "SWITCHONE_OLLAMA_MODEL"),
    "gemini_api_key": (str, "", "SWITCHONE_GEMINI_API_KEY"),
    "gemini_model": (str, "gemini-3.8-flash", "SWITCHONE_GEMINI_MODEL"),
    "premium_provider": (str, "openai", "SWITCHONE_PREMIUM_PROVIDER"),
    "premium_base_url": (str, "", "SWITCHONE_PREMIUM_BASE_URL"),
    "premium_model": (str, "gpt-5.5", "SWITCHONE_PREMIUM_MODEL"),
    "premium_api_key": (str, "", "SWITCHONE_PREMIUM_API_KEY"),
    "request_timeout_s": (float, 30.0, "SWITCHONE_REQUEST_TIMEOUT_S"),
    "low_confidence_threshold": (float, 0.55, "SWITCHONE_LOW_CONFIDENCE_THRESHOLD"),
    "min_answer_chars": (int, 5, "SWITCHONE_MIN_ANSWER_CHARS"),
    "premium_price_in": (float, DEFAULT_PREMIUM_PRICE["input"], "SWITCHONE_PREMIUM_PRICE_IN"),
    "premium_price_out": (float, DEFAULT_PREMIUM_PRICE["output"], "SWITCHONE_PREMIUM_PRICE_OUT"),
}

assert set(_SPEC) == {f.name for f in fields(Settings)}


def _convert(name: str, raw: Any) -> Any:
    conv, default, _ = _SPEC[name]
    try:
        return conv(raw)
    except (TypeError, ValueError):
        return default


def get_settings() -> Settings:
    stored = db.get_all_settings()
    values: dict[str, Any] = {}
    for name, (_, default, env_name) in _SPEC.items():
        if name in stored:
            values[name] = _convert(name, stored[name])
        else:
            env_value = config.env(env_name)
            values[name] = _convert(name, env_value) if env_value is not None else default
    if values["premium_provider"] not in PREMIUM_FAMILIES:
        values["premium_provider"] = "openai"
    for secret in SECRET_FIELDS:
        register_secret(values[secret])
    return Settings(**values)


def mask(value: str) -> str:
    """Show only that a key exists and its last 4 characters."""
    if not value:
        return ""
    if len(value) <= 8:
        return "••••"
    return "••••" + value[-4:]


def public_settings() -> dict[str, Any]:
    s = get_settings()
    out: dict[str, Any] = {}
    for f in fields(Settings):
        value = getattr(s, f.name)
        if f.name in SECRET_FIELDS:
            out[f.name] = mask(value)
            out[f"{f.name}_set"] = bool(value)
        else:
            out[f.name] = value
    out["premium_effective_base_url"] = s.premium_base()
    out["admin_token_required"] = config.admin_token() is not None
    out["storage_note"] = "Settings, including API keys, are stored in plain text in the local SQLite database."
    return out


def update_settings(patch: dict[str, Any]) -> list[str]:
    """Apply a partial update. None means unchanged; "" clears a key. Returns changed names."""
    current = get_settings()
    changed: list[str] = []
    for name, value in patch.items():
        if name not in _SPEC or value is None:
            continue
        if name in SECRET_FIELDS:
            value = str(value).strip()
            if value.startswith("••••"):
                continue  # the masked placeholder was sent back; keep the stored key
            old = getattr(current, name)
            if value == "":
                db.set_setting(name, "")
                forget_secret(old)
            else:
                db.set_setting(name, value)
                register_secret(value)
            if value != old:
                changed.append(name)
            continue
        new_value = _convert(name, value)
        if new_value != getattr(current, name):
            changed.append(name)
        db.set_setting(name, str(new_value))
    # Field names only; values (and especially keys) are never logged.
    log_event(log, "settings.updated", changed=changed)
    return changed
