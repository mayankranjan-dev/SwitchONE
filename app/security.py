"""API authentication and rate limiting helpers.

NOT YET WIRED IN: nothing in app.main imports this module, so setting the
variables below currently has no effect. They are read through app.config:

    SWITCHONE_API_TOKEN=<secret>     every API call needs the token
    SWITCHONE_RATE_LIMIT=60/minute   per-client request ceiling
    SWITCHONE_TRUST_PROXY=1          use X-Forwarded-For as the client key

SwitchOne is designed to run on your own machine and the run scripts bind to
127.0.0.1, so a local install needs neither feature.

Authentication accepts either header:

    X-API-Token: <token>
    Authorization: Bearer <token>

Tokens are compared with hmac.compare_digest so a wrong token takes the same
time to reject regardless of how many characters matched.

The rate limiter is a token bucket held in this process's memory. That is the
right trade-off for a single-process deployment (the default, and what the
Dockerfile runs) but it means each worker keeps its own count if you scale
uvicorn to several workers, and all counts reset when the process restarts. A
shared store such as Redis would be needed for a multi-process deployment.
"""

from __future__ import annotations

import hmac
import re
import threading
import time
from dataclasses import dataclass

from starlette.requests import Request

from app import config

# Paths that never need a token: the dashboard shell, its assets, the API docs and
# the health probes a container orchestrator calls before it can know any token.
PUBLIC_PREFIXES = ("/static/",)
PUBLIC_PATHS = frozenset({
    "/",
    "/favicon.ico",
    "/health",
    "/health/live",
    "/health/ready",
    "/docs",
    "/docs/oauth2-redirect",
    "/redoc",
    "/openapi.json",
})

_PERIOD_SECONDS = {
    "s": 1.0, "sec": 1.0, "second": 1.0, "seconds": 1.0,
    "m": 60.0, "min": 60.0, "minute": 60.0, "minutes": 60.0,
    "h": 3600.0, "hour": 3600.0, "hours": 3600.0,
    "d": 86400.0, "day": 86400.0, "days": 86400.0,
}
_RATE_RE = re.compile(r"^\s*(\d+)\s*/\s*(\d*)\s*([a-z]+)\s*$", re.I)


def is_public_path(path: str) -> bool:
    return path in PUBLIC_PATHS or path.startswith(PUBLIC_PREFIXES)


# ------------------------------------------------------------------ auth

def token_matches(provided: str | None, expected: str) -> bool:
    """Constant-time comparison of a presented token against the configured one."""
    if not provided:
        return False
    return hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))


def presented_token(headers: dict[str, str] | None = None, *, x_api_token: str | None = None,
                    authorization: str | None = None) -> str | None:
    """Pull a token out of either supported header, preferring X-API-Token."""
    if headers is not None:
        x_api_token = headers.get("x-api-token")
        authorization = headers.get("authorization")
    if x_api_token and x_api_token.strip():
        return x_api_token.strip()
    if authorization:
        scheme, _, value = authorization.partition(" ")
        if scheme.lower() == "bearer" and value.strip():
            return value.strip()
    return None


def check_request_token(request: Request) -> bool:
    """True when the request may proceed: no token configured, or a correct one was sent."""
    expected = config.api_token()
    if expected is None:
        return True
    if is_public_path(request.url.path):
        return True
    return token_matches(presented_token(dict(request.headers)), expected)


# ------------------------------------------------------------ rate limiting

def parse_rate_limit(raw: str | None) -> tuple[int, float] | None:
    """Parse "60/minute", "100/30s", "10/second" into (max_requests, window_seconds).

    Returns None when the value is empty or cannot be understood, which disables
    the limiter rather than failing the process at start-up.
    """
    if not raw or not raw.strip():
        return None
    match = _RATE_RE.match(raw)
    if not match:
        return None
    count = int(match.group(1))
    multiple = int(match.group(2)) if match.group(2) else 1
    unit = _PERIOD_SECONDS.get(match.group(3).lower())
    if count <= 0 or unit is None or multiple <= 0:
        return None
    return count, unit * multiple


@dataclass
class Decision:
    """Outcome of one limiter check."""

    allowed: bool
    limit: int
    remaining: int
    retry_after: float


class RateLimiter:
    """Token bucket per client key.

    Each key gets `limit` tokens that refill steadily over `window` seconds, so a
    client may burst up to the full limit and then settles at limit/window.
    """

    # Keys idle for this multiple of the window are dropped, so a long-running
    # server does not accumulate one entry per IP it has ever seen.
    IDLE_WINDOWS = 4
    PRUNE_EVERY = 256

    def __init__(self, limit: int, window: float) -> None:
        if limit <= 0 or window <= 0:
            raise ValueError("rate limit and window must both be positive")
        self.limit = limit
        self.window = window
        self._rate = limit / window
        self._buckets: dict[str, tuple[float, float]] = {}  # key -> (tokens, updated_at)
        self._lock = threading.Lock()
        self._checks = 0

    def check(self, key: str, now: float | None = None, cost: float = 1.0) -> Decision:
        now = time.monotonic() if now is None else now
        with self._lock:
            self._checks += 1
            if self._checks % self.PRUNE_EVERY == 0:
                self._prune(now)
            tokens, updated = self._buckets.get(key, (float(self.limit), now))
            tokens = min(float(self.limit), tokens + (now - updated) * self._rate)
            if tokens >= cost:
                tokens -= cost
                self._buckets[key] = (tokens, now)
                return Decision(True, self.limit, int(tokens), 0.0)
            self._buckets[key] = (tokens, now)
            retry_after = (cost - tokens) / self._rate
            return Decision(False, self.limit, 0, retry_after)

    def _prune(self, now: float) -> None:
        cutoff = now - self.window * self.IDLE_WINDOWS
        stale = [k for k, (_, updated) in self._buckets.items() if updated < cutoff]
        for key in stale:
            self._buckets.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()
            self._checks = 0


def build_rate_limiter() -> RateLimiter | None:
    """A limiter from SWITCHONE_RATE_LIMIT, or None when it is unset or unparseable."""
    parsed = parse_rate_limit(config.rate_limit())
    if parsed is None:
        return None
    return RateLimiter(*parsed)


def client_key(request: Request) -> str:
    """Identify the caller for rate limiting.

    X-Forwarded-For is only trusted when SWITCHONE_TRUST_PROXY is set, because a
    client can otherwise send any value and get a fresh bucket per request.
    """
    if config.trust_proxy():
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            first = forwarded.split(",")[0].strip()
            if first:
                return first
    client = request.client
    return client.host if client and client.host else "unknown"
