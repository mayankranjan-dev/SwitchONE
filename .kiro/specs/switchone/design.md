# SwitchOne: Design

## Overview

One FastAPI process serves the JSON API and the static dashboard. Routing is a local, deterministic pipeline: feature extraction, a scikit-learn pipeline, a small decision function, then provider selection with fallback and a single escalation retry. Every request is written to SQLite. Stats and eval results are computed from that database.

```mermaid
flowchart LR
  C[Client / Dashboard] -->|POST /route| API[FastAPI]
  API --> F[features.py]
  F --> M[classifier.joblib<br/>Scaler + LogisticRegression]
  M --> D[router/decision.py]
  D --> E[router/engine.py]
  E -->|preferred / fallback| P{Providers}
  P --> O[ollama<br/>simple]
  P --> G[gemini<br/>medium]
  P --> PR[premium<br/>complex]
  P --> S[simulated<br/>all tiers]
  E --> DB[(SQLite)]
  DB --> ST[stats / logs / eval]
  ST --> API
```

## Layout

```
app/
  __init__.py          version
  config.py            paths, env defaults, .env loader
  logging_setup.py     JSON log formatter
  prices.py            all price estimates (single config file)
  db.py                sqlite schema + queries
  settings_store.py    settings with masking
  schemas.py           Pydantic models
  main.py              app factory, lifespan (seed + eval), static files
  api/routes.py        endpoints
  classifier/features.py, classifier/model.py
  router/decision.py   thresholds + decide()
  router/engine.py     provider selection, fallback, escalation, logging
  providers/base.py, simulated.py, ollama.py, gemini.py, premium.py, registry.py
  services/costs.py, stats.py, evaluation.py, traffic.py
  static/index.html, css/app.css, js/*.js
data/labeled_prompts.csv, data/eval_prompts.txt, data/sample_traffic.txt
models/classifier.joblib (generated)
scripts/train_classifier.py, scripts/eval_router.py
tests/
```

## Tiers and providers

| Tier | Preferred provider | Simulated stand-in | Fallback order |
|---|---|---|---|
| simple | ollama `llama3.2:1b` | `sim-small` | ollama, gemini, premium, simulated |
| medium | gemini `gemini-3.8-flash` | `sim-mid` | gemini, premium, ollama, simulated |
| complex | premium (configurable) | `sim-large` | premium, gemini, ollama, simulated |

Fallback order: preferred first, then higher tiers, then lower tiers, then the simulated stand-in for the tier. Simulated is always available, so a request always gets a result. `fallback_used` is set only when the preferred provider was unavailable and a different provider answered. If no real provider in the tier's list is set up (`status.configured` false: no key, Ollama unreachable), the simulated stand-in is the tier's configured route: no fallback, and a `route_note` is stored instead. Databases from before this rule (`PRAGMA user_version` < 2) are migrated on start: the old records where every real provider was listed as unavailable get un-flagged.

Model errors: a `ProviderError(kind="model")` (HTTP 404, or 400/422 whose message is about the model) records a rejection keyed on provider, model and URL, excludes that provider, and tries the next candidate for the same tier. This is a fallback, not an escalation. Rejected providers report `available=false` with the provider's message until the model changes, settings are saved, a Test model call succeeds, or 10 minutes pass. `POST /providers/test-model/{name}` sends one 16-token request using optional unsaved values and returns the provider's own error text.

Escalation: when an attempt raises, exceeds `request_timeout_s`, or returns fewer than `min_answer_chars` characters, the router retries once at the next tier up (excluding the provider that just failed). At the top tier it retries once with the next available provider. If the retry also fails, the response carries `error` and an empty answer.

Provider interface (`app/providers/base.py`): `async available() -> bool`, `async status() -> ProviderStatus`, `async generate(prompt) -> {text, tokens_in, tokens_out, latency_ms, tokens_estimated}`. Ollama availability is cached per URL+model and warmed at startup; after 10 seconds the cached value is still used while a background probe refreshes it (stale-while-revalidate), so a missing Ollama never adds connection-timeout delay to routed requests. On Render (`RENDER` env var set) Ollama's reason explains that no local Ollama server exists on the host.

Premium supports two families: `openai` (any OpenAI-compatible `/chat/completions` endpoint, base URL configurable) and `anthropic` (`/v1/messages`).

## Classifier

Features (`app/classifier/features.py`), in fixed order: `char_length` (log), `word_count` (log), `code_markers`, `math_markers`, `q_factual`, `q_explain`, `q_task`, `reasoning_keywords`, `multi_step_cues`, `sentence_count`. The pipeline is `StandardScaler -> LogisticRegression(multinomial, C=1.0, class_weight=balanced)`. Contributions for the predicted class are `coef[class] * scaled_value`; the top three positive contributors are reported.

Decision (`app/router/decision.py`): tier = argmax probability; score = `P(medium)*0.5 + P(complex)*1.0`; confidence = max probability. If confidence is below `low_confidence_threshold` (default 0.55) and the tier is not already complex, route one tier up. The model is trained at install time by the run scripts and Docker build; the app also trains in memory if the file is missing.

## Costs

`app/prices.py` holds USD per 1M tokens, all estimates: ollama 0/0, gemini 0.75/3.75 (paid-tier list price; the free tier is $0), premium and the hypothetical baseline default to 3.00/15.00 and can be changed in Settings. Simulated models are priced like the tier they stand in for. `est_cost` uses the serving model's price; `baseline_cost` prices the same tokens at the hypothetical premium price. Savings = baseline minus actual. Tokens come from the provider when reported, otherwise `ceil(chars / 4)` and `tokens_estimated=true`.

## Data model (SQLite)

- `requests`: id, ts (epoch), prompt, answer, tier, served_tier, score, confidence, probabilities, reasoning, top_features, features, provider, model, simulated, latency_ms, tokens_in, tokens_out, tokens_estimated, est_cost, baseline_cost, escalated, escalation_reason, fallback_used, fallback_reason, attempts, error, source.
- `settings`: key, value (plain text, local only).
- `evals`: id, ts, status, method, judge, simulated_demo, n, quality_retained, savings_pct, routed_cost, baseline_cost, reference_provider, reference_model, details, error.

## Settings

Stored in SQLite; precedence DB > environment (`SWITCHONE_*`, optionally from `.env`) > built-in default. `GET /settings` returns keys masked as `••••` plus the last 4 characters and a `*_set` flag. `PUT /settings`: omitted or `null` key fields are unchanged, `""` clears. Keys are never logged (the settings log line lists changed field names only). Optional `SWITCHONE_ADMIN_TOKEN` guards `PUT /settings` for public deployments.

## Quality eval

`app/services/evaluation.py`: reference provider = highest-tier available real provider, else `sim-large`. For each of 50 prompts in `data/eval_prompts.txt`: route (not logged to the request table), then get the reference answer directly (reused when the router already chose the reference model). Judge: when a real provider is available, it scores the routed answer against the reference 0-10; unparseable judge output falls back to similarity for that item. Otherwise the similarity is cosine similarity over content-word counts. Quality retained = mean score. Savings = 1 - routed cost / (reference tokens at the premium baseline price). Only-simulated results are flagged `simulated_demo`.

## First start

In the lifespan handler: init DB, load or train the classifier, then if the request table is empty, start a background task that seeds ~90 records from `data/sample_traffic.txt` (timestamps spread over the last 30 days, `source=seed`) and then runs the eval. Seeding and eval skip the simulated provider's artificial sleep but still report its simulated latency.

## Frontend

`app/static/index.html` with hash routing (`#/overview`, `#/playground`, `#/logs`, `#/settings`), `css/app.css` using CSS variables for the palette, and plain ES modules in `js/`. The chart is hand-written inline SVG (bars for requests, polyline for savings, dashed grid lines, hidden data table for screen readers). Icons use Material Symbols; if the font does not load within 2.5s, each icon's text is replaced with its `data-fb` fallback. The Request log drawer is a `role="dialog"` with Escape to close and focus return.

## Error handling

Provider failures are caught per attempt and recorded in `attempts`. Validation errors return 422. Unknown log id or provider returns 404. The UI renders explicit loading, empty and error states per panel.

## Testing

pytest with a temp DB (`SWITCHONE_DB_PATH`), seeding disabled (`SWITCHONE_SEED_ON_START=0`) and Ollama pointed at an unreachable port. Fake providers exercise fallback, escalation and total failure.
