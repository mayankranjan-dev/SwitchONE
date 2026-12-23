"""SQLite storage for requests, settings and eval results (standard sqlite3).

A short-lived connection is opened per operation, which keeps the module safe to
call from FastAPI's thread pool and from background tasks.
"""

from __future__ import annotations

import contextlib
import json
import sqlite3
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from app import config

_write_lock = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    source TEXT NOT NULL DEFAULT 'api',
    prompt TEXT NOT NULL,
    answer TEXT NOT NULL DEFAULT '',
    tier TEXT NOT NULL,
    served_tier TEXT,
    classifier_tier TEXT,
    score REAL,
    confidence REAL,
    probabilities TEXT,
    reasoning TEXT,
    top_features TEXT,
    features TEXT,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    simulated INTEGER NOT NULL DEFAULT 0,
    latency_ms REAL NOT NULL DEFAULT 0,
    tokens_in INTEGER NOT NULL DEFAULT 0,
    tokens_out INTEGER NOT NULL DEFAULT 0,
    tokens_estimated INTEGER NOT NULL DEFAULT 0,
    est_cost REAL NOT NULL DEFAULT 0,
    baseline_cost REAL NOT NULL DEFAULT 0,
    escalated INTEGER NOT NULL DEFAULT 0,
    escalation_reason TEXT,
    fallback_used INTEGER NOT NULL DEFAULT 0,
    fallback_reason TEXT,
    attempts TEXT,
    error TEXT,
    route_note TEXT
);
CREATE INDEX IF NOT EXISTS idx_requests_ts ON requests(ts);
CREATE INDEX IF NOT EXISTS idx_requests_tier ON requests(tier);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS evals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    finished_ts REAL,
    status TEXT NOT NULL,
    method TEXT,
    judge TEXT,
    simulated_demo INTEGER NOT NULL DEFAULT 0,
    n INTEGER NOT NULL DEFAULT 0,
    quality_retained REAL,
    savings_pct REAL,
    routed_cost REAL,
    baseline_cost REAL,
    reference_provider TEXT,
    reference_model TEXT,
    summary TEXT,
    details TEXT,
    error TEXT
);
"""

# A note on the suppressed S608 warnings below. Every query in this module binds user-supplied
# VALUES as parameters (?). The only interpolated fragments are column and clause names taken
# from the module-level constants in this file (REQUEST_COLUMNS, the _filter_sql clauses) or from
# keyword-argument names validated against those constants, never from request data. SQL
# identifiers cannot be parameterised in sqlite3, so interpolation is the only option here.

JSON_COLUMNS = {"probabilities", "top_features", "features", "attempts", "details"}
BOOL_COLUMNS = {"simulated", "tokens_estimated", "escalated", "fallback_used", "simulated_demo"}

REQUEST_COLUMNS = [
    "ts", "source", "prompt", "answer", "tier", "served_tier", "classifier_tier", "score",
    "confidence", "probabilities", "reasoning", "top_features", "features", "provider", "model",
    "simulated", "latency_ms", "tokens_in", "tokens_out", "tokens_estimated", "est_cost",
    "baseline_cost", "escalated", "escalation_reason", "fallback_used", "fallback_reason",
    "attempts", "error", "route_note",
]

# Columns update_eval() is allowed to write. Keeping this explicit means the interpolated
# column names in that query can never come from anywhere but this list.
EVAL_COLUMNS = {
    "finished_ts", "status", "method", "judge", "simulated_demo", "n", "quality_retained",
    "savings_pct", "routed_cost", "baseline_cost", "reference_provider", "reference_model",
    "summary", "details", "error",
}

# PRAGMA user_version history:
#   0/1  original schema; every simulated-only request was flagged fallback_used
#   2    route_note column; simulated stand-ins that are the configured route are not fallbacks
SCHEMA_VERSION = 2

_SIM_STAND_IN = {"simple": "sim-small", "medium": "sim-mid", "complex": "sim-large"}
_OLD_ALL_UNAVAILABLE = ("ollama unavailable", "gemini unavailable", "premium unavailable")


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    path = config.db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with _write_lock, connect() as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(SCHEMA)
        _migrate(conn)


def _migrate(conn: sqlite3.Connection) -> None:
    version = int(conn.execute("PRAGMA user_version").fetchone()[0])
    if version >= SCHEMA_VERSION:
        return
    columns = {r["name"] for r in conn.execute("PRAGMA table_info(requests)").fetchall()}
    if "route_note" not in columns:
        conn.execute("ALTER TABLE requests ADD COLUMN route_note TEXT")
    _correct_old_fallbacks(conn)
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def _correct_old_fallbacks(conn: sqlite3.Connection) -> int:
    """Version-1 databases flagged every simulated answer as a fallback. Un-flag the records where
    the old log itself shows no real provider was available (all three listed as unavailable), which
    is exactly the "simulated is the configured route" case under the current rule."""
    rows = conn.execute(
        "SELECT id, tier, reasoning, fallback_reason FROM requests"
        " WHERE simulated = 1 AND fallback_used = 1 AND fallback_reason LIKE 'Preferred provider % was unavailable (%'"
    ).fetchall()
    fixed = 0
    for r in rows:
        old = r["fallback_reason"] or ""
        head = old.split(")", 1)[0]
        if not all(marker in head for marker in _OLD_ALL_UNAVAILABLE):
            continue
        note = (
            f"No real provider is set up for the {r['tier']} tier, so its simulated stand-in "
            f"{_SIM_STAND_IN.get(r['tier'], 'simulated')} is the configured route."
        )
        reasoning = (r["reasoning"] or "").replace(" Fallback: " + old, " Route: " + note)
        conn.execute(
            "UPDATE requests SET fallback_used = 0, fallback_reason = NULL, route_note = ?, reasoning = ?"
            " WHERE id = ?",
            (note, reasoning, r["id"]),
        )
        fixed += 1
    return fixed


def _new_id(cur: sqlite3.Cursor) -> int:
    """The row id of a just-executed INSERT. sqlite3 types lastrowid as optional."""
    if cur.lastrowid is None:  # pragma: no cover - sqlite always sets this after an INSERT
        raise RuntimeError("INSERT did not return a row id")
    return int(cur.lastrowid)


def _encode(column: str, value: Any) -> Any:
    if column in JSON_COLUMNS and value is not None and not isinstance(value, str):
        return json.dumps(value)
    if column in BOOL_COLUMNS:
        return 1 if value else 0
    return value


def _decode_row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    out: dict[str, Any] = {}
    for key in row.keys():  # noqa: SIM118 - sqlite3.Row has .keys() but is not a Mapping
        value = row[key]
        if key in JSON_COLUMNS and isinstance(value, str):
            with contextlib.suppress(json.JSONDecodeError):
                value = json.loads(value)
        elif key in BOOL_COLUMNS:
            value = bool(value)
        out[key] = value
    return out


# ---------------------------------------------------------------- requests

def insert_request(record: dict[str, Any]) -> int:
    values = [_encode(c, record.get(c)) for c in REQUEST_COLUMNS]
    if values[0] is None:
        values[0] = time.time()
    placeholders = ",".join("?" for _ in REQUEST_COLUMNS)
    with _write_lock, connect() as conn:
        cur = conn.execute(
            f"INSERT INTO requests ({','.join(REQUEST_COLUMNS)}) VALUES ({placeholders})",  # noqa: S608
            values,
        )
        return _new_id(cur)


def count_requests() -> int:
    with connect() as conn:
        return int(conn.execute("SELECT COUNT(*) FROM requests").fetchone()[0])


def get_request(request_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchone()
    return _decode_row(row)


def _filter_sql(filters: dict[str, Any]) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if filters.get("since") is not None:
        clauses.append("ts >= ?")
        params.append(filters["since"])
    if filters.get("tier"):
        clauses.append("tier = ?")
        params.append(filters["tier"])
    if filters.get("model"):
        clauses.append("model = ?")
        params.append(filters["model"])
    if filters.get("simulated") is not None:
        clauses.append("simulated = ?")
        params.append(1 if filters["simulated"] else 0)
    if filters.get("escalated") is not None:
        clauses.append("escalated = ?")
        params.append(1 if filters["escalated"] else 0)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    return where, params


def list_requests(filters: dict[str, Any], limit: int, offset: int) -> tuple[list[dict[str, Any]], int]:
    where, params = _filter_sql(filters)
    with connect() as conn:
        total = int(conn.execute(f"SELECT COUNT(*) FROM requests{where}", params).fetchone()[0])  # noqa: S608
        rows = conn.execute(
            f"SELECT * FROM requests{where} ORDER BY ts DESC, id DESC LIMIT ? OFFSET ?",  # noqa: S608
            [*params, limit, offset],
        ).fetchall()
    return [_decode_row(r) for r in rows], total  # type: ignore[misc]


def requests_since(since: float) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, ts, tier, served_tier, provider, model, simulated, latency_ms, tokens_in,"
            " tokens_out, est_cost, baseline_cost, escalated, fallback_used, error, source,"
            " substr(prompt, 1, 120) AS prompt"
            " FROM requests WHERE ts >= ? ORDER BY ts ASC",
            (since,),
        ).fetchall()
    return [_decode_row(r) for r in rows]  # type: ignore[misc]


def distinct_models() -> list[str]:
    with connect() as conn:
        rows = conn.execute("SELECT DISTINCT model FROM requests ORDER BY model").fetchall()
    return [r[0] for r in rows]


# ---------------------------------------------------------------- settings

def get_all_settings() -> dict[str, str]:
    with connect() as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
    return {r["key"]: r["value"] for r in rows}


def set_setting(key: str, value: str) -> None:
    with _write_lock, connect() as conn:
        conn.execute(
            "INSERT INTO settings(key, value) VALUES(?, ?)"
            " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )


def delete_setting(key: str) -> None:
    with _write_lock, connect() as conn:
        conn.execute("DELETE FROM settings WHERE key = ?", (key,))


# ---------------------------------------------------------------- evals

def create_eval() -> int:
    with _write_lock, connect() as conn:
        cur = conn.execute("INSERT INTO evals(ts, status) VALUES(?, 'running')", (time.time(),))
        return _new_id(cur)


def update_eval(eval_id: int, **fields: Any) -> None:
    if not fields:
        return
    unknown = sorted(set(fields) - EVAL_COLUMNS)
    if unknown:
        raise ValueError(f"unknown evals column(s): {', '.join(unknown)}")
    cols = ", ".join(f"{k} = ?" for k in fields)
    values = [_encode(k, v) for k, v in fields.items()]
    with _write_lock, connect() as conn:
        conn.execute(f"UPDATE evals SET {cols} WHERE id = ?", [*values, eval_id])  # noqa: S608


def latest_eval(include_running: bool = True) -> dict[str, Any] | None:
    query = "SELECT * FROM evals"
    if not include_running:
        query += " WHERE status = 'done'"
    query += " ORDER BY id DESC LIMIT 1"
    with connect() as conn:
        row = conn.execute(query).fetchone()
    return _decode_row(row)


def latest_finished_eval() -> dict[str, Any] | None:
    return latest_eval(include_running=False)


def mark_stale_evals() -> None:
    """Evals left 'running' by a previous process can never finish; mark them."""
    with _write_lock, connect() as conn:
        conn.execute(
            "UPDATE evals SET status = 'error', error = 'Interrupted by a server restart'"
            " WHERE status = 'running'"
        )
