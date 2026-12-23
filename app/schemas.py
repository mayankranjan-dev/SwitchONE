"""Pydantic request/response models."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.config import MAX_PROMPT_CHARS


class RouteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt: str = Field(..., min_length=1, max_length=MAX_PROMPT_CHARS)
    source: Literal["api", "playground"] = "api"

    @field_validator("prompt")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("prompt must not be blank")
        return v.strip()


class TopFeature(BaseModel):
    name: str
    label: str
    value: float
    contribution: float


class Attempt(BaseModel):
    provider: str
    model: str
    tier: str
    simulated: bool
    ok: bool
    error: str | None
    error_kind: str | None = None
    provider_message: str | None = None
    degraded: bool = False
    latency_ms: float
    tokens_in: int
    tokens_out: int
    tokens_estimated: bool
    cost: float


class RouteResponse(BaseModel):
    id: int | None
    answer: str
    model_used: str
    provider: str
    tier: str
    served_tier: str
    classifier_tier: str
    score: float
    confidence: float
    probabilities: dict[str, float]
    low_confidence_bump: bool
    reasoning: str
    top_features: list[TopFeature]
    features: dict[str, float]
    latency_ms: float
    tokens_in: int
    tokens_out: int
    tokens_estimated: bool
    est_cost: float
    baseline_cost: float
    savings: float
    escalated: bool
    escalation_reason: str | None
    fallback_used: bool
    fallback_reason: str | None
    route_note: str | None = None
    simulated: bool
    attempts: list[Attempt]
    error: str | None
    source: str


class SettingsUpdate(BaseModel):
    """Partial update. Omit a field (or send null) to keep it. Send "" for a key to clear it."""

    model_config = ConfigDict(extra="forbid")

    ollama_url: str | None = Field(None, max_length=300)
    ollama_model: str | None = Field(None, min_length=1, max_length=120)
    gemini_api_key: str | None = Field(None, max_length=400)
    gemini_model: str | None = Field(None, min_length=1, max_length=120)
    premium_provider: Literal["openai", "anthropic"] | None = None
    premium_base_url: str | None = Field(None, max_length=300)
    premium_model: str | None = Field(None, min_length=1, max_length=120)
    premium_api_key: str | None = Field(None, max_length=400)
    request_timeout_s: float | None = Field(None, ge=1, le=300)
    low_confidence_threshold: float | None = Field(None, ge=0.34, le=0.99)
    min_answer_chars: int | None = Field(None, ge=0, le=500)
    premium_price_in: float | None = Field(None, ge=0, le=1000)
    premium_price_out: float | None = Field(None, ge=0, le=1000)

    @field_validator("ollama_url", "premium_base_url")
    @classmethod
    def http_url(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip()
        if v == "":
            return v
        if not v.startswith(("http://", "https://")):
            raise ValueError("must start with http:// or https://")
        return v.rstrip("/")

    @field_validator("ollama_model", "gemini_model", "premium_model")
    @classmethod
    def model_name(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip()
        if not v or any(c.isspace() for c in v) or v.startswith("/"):
            raise ValueError("invalid model name")
        return v

    @field_validator("gemini_model")
    @classmethod
    def gemini_model_chars(cls, v: str | None) -> str | None:
        # The Gemini model name is part of the request URL path, so keep it to safe characters.
        if v is not None and not all(c.isalnum() or c in "-._" for c in v):
            raise ValueError("Gemini model names use letters, digits, '-', '.' and '_' only")
        return v


class SimulateTrafficRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    count: int | None = Field(None, ge=1, le=200)


class TestModelRequest(BaseModel):
    """Test a model name before (or without) saving it. Omitted fields use the saved settings.

    api_key is optional so a key typed into the form can be checked before saving; it is used
    for this one request only and is never stored or logged.
    """

    __test__ = False  # not a pytest test class
    model_config = ConfigDict(extra="forbid")

    model: str | None = Field(None, max_length=120)
    url: str | None = Field(None, max_length=300, description="Ollama URL or premium base URL")
    premium_provider: Literal["openai", "anthropic"] | None = None
    api_key: str | None = Field(None, max_length=400)

    @field_validator("url")
    @classmethod
    def http_url(cls, v: str | None) -> str | None:
        if v is None or v.strip() == "":
            return None
        v = v.strip()
        if not v.startswith(("http://", "https://")):
            raise ValueError("must start with http:// or https://")
        return v.rstrip("/")

    @field_validator("model", "api_key")
    @classmethod
    def strip(cls, v: str | None) -> str | None:
        return v.strip() if isinstance(v, str) else v


class TestModelResult(BaseModel):
    __test__ = False

    name: str
    model: str
    ok: bool
    message: str
    status: int | None = None
    provider_message: str | None = None
    model_error: bool = False
    latency_ms: float


class ProviderTestResult(BaseModel):
    name: str
    ok: bool
    message: str
    latency_ms: float


JSONDict = dict[str, Any]
