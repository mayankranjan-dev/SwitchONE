"""Databases written by the first release flagged every simulated answer as a fallback."""

import json
import sqlite3
from contextlib import closing

from app import config, db

OLD_SCHEMA = """
CREATE TABLE requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, source TEXT NOT NULL DEFAULT 'api',
    prompt TEXT NOT NULL, answer TEXT NOT NULL DEFAULT '', tier TEXT NOT NULL, served_tier TEXT,
    classifier_tier TEXT, score REAL, confidence REAL, probabilities TEXT, reasoning TEXT, top_features TEXT,
    features TEXT, provider TEXT NOT NULL, model TEXT NOT NULL, simulated INTEGER NOT NULL DEFAULT 0,
    latency_ms REAL NOT NULL DEFAULT 0, tokens_in INTEGER NOT NULL DEFAULT 0, tokens_out INTEGER NOT NULL DEFAULT 0,
    tokens_estimated INTEGER NOT NULL DEFAULT 0, est_cost REAL NOT NULL DEFAULT 0,
    baseline_cost REAL NOT NULL DEFAULT 0,
    escalated INTEGER NOT NULL DEFAULT 0, escalation_reason TEXT, fallback_used INTEGER NOT NULL DEFAULT 0,
    fallback_reason TEXT, attempts TEXT, error TEXT
);
"""

OLD_SIM_REASON = ("Preferred provider ollama for the simple tier was unavailable (ollama unavailable; "
                  "gemini unavailable; premium unavailable); used simulated (sim-small).")
OLD_REAL_REASON = ("Preferred provider ollama for the simple tier was unavailable (ollama unavailable); "
                   "used gemini (gemini-3.8-flash).")


def _old_row(conn, provider, model, simulated, reason):
    reasoning = f"Classifier predicted simple. Served by {provider} ({model}). Fallback: {reason}"
    conn.execute(
        "INSERT INTO requests (ts, source, prompt, tier, provider, model, simulated, fallback_used,"
        " fallback_reason, reasoning, attempts) VALUES (1, 'seed', 'p', 'simple', ?, ?, ?, 1, ?, ?, ?)",
        (provider, model, simulated, reason, reasoning, json.dumps([])),
    )


def test_old_database_is_migrated(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    monkeypatch.setenv("SWITCHONE_DB_PATH", str(path))
    conn = sqlite3.connect(path)
    conn.executescript(OLD_SCHEMA)
    _old_row(conn, "simulated", "sim-small", 1, OLD_SIM_REASON)
    _old_row(conn, "gemini", "gemini-3.8-flash", 0, OLD_REAL_REASON)
    conn.commit()
    conn.close()

    db.init_db()
    db.init_db()  # idempotent

    sim = db.get_request(1)
    assert sim["fallback_used"] is False
    assert sim["fallback_reason"] is None
    assert "configured route" in sim["route_note"] and "sim-small" in sim["route_note"]
    assert "Fallback:" not in sim["reasoning"] and "Route:" in sim["reasoning"]

    real = db.get_request(2)          # a real provider covering another tier stays a fallback
    assert real["fallback_used"] is True and real["fallback_reason"] == OLD_REAL_REASON

    # sqlite3.Connection.__exit__ commits but does not close, so wrap it in closing().
    with closing(sqlite3.connect(config.db_path())) as c:
        assert c.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION


def test_new_database_has_current_version():
    with closing(sqlite3.connect(config.db_path())) as c:
        assert c.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION
        cols = {r[1] for r in c.execute("PRAGMA table_info(requests)")}
    assert "route_note" in cols
