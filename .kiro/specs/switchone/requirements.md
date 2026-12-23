# SwitchOne: Requirements

SwitchOne is a cost-aware LLM router. A local scikit-learn classifier scores each prompt's complexity, the router sends it to the cheapest tier that should handle it, and a dashboard reports spend, savings versus always using a premium model, and a measured quality-retention number.

## R1. Routing endpoint

User story: As a developer, I want to send a prompt to one endpoint and get an answer from a suitably priced model, with the reasoning attached.

Acceptance criteria:
1. WHEN a client sends `POST /route` with `{"prompt": "..."}` THEN SwitchOne SHALL classify the prompt locally (no LLM call), pick a tier, call a provider, log the request to SQLite and return `answer, model_used, provider, tier, confidence, reasoning, top_features, latency_ms, tokens_in, tokens_out, est_cost, escalated, fallback_used, simulated`.
2. WHEN the prompt is empty, whitespace only or longer than 20,000 characters THEN SwitchOne SHALL reject it with HTTP 422.
3. WHEN every provider fails THEN SwitchOne SHALL return HTTP 200 with an empty-answer result, an `error` message and the attempts made, and SHALL NOT crash.

## R2. Zero setup

1. `run.bat` (Windows) and `run.sh` (Mac/Linux) SHALL create a venv, install pinned requirements, train the classifier if missing and start the server on `http://localhost:8000`.
2. WHEN the server starts with an empty request log THEN it SHALL seed the log with sample traffic and run the quality eval as a background task.
3. Every record served by the simulated provider SHALL carry `simulated=true`; seeded records SHALL be labelled `source=seed`.
4. The app SHALL be fully usable with no API keys, no Ollama and no internet.
5. All provider settings SHALL be editable on the Settings page; no file editing is required.

## R3. Providers

1. All providers SHALL implement `available()` and `generate(prompt) -> {text, tokens_in, tokens_out, latency_ms}`.
2. `simulated` SHALL always be available, return clearly labelled template answers with tier-specific latency and behaviour, and be flagged simulated in logs and UI.
3. `ollama` (model `llama3.2:1b`, simple tier) SHALL be available only when the configured URL (default `http://localhost:11434`) is reachable and the model is installed. Settings SHALL offer a Test connection button.
4. `gemini` (medium tier) SHALL be available only when a key is set; it SHALL use the Gemini `generateContent` REST endpoint with a free-tier model (`gemini-3.8-flash`, verified against ai.google.dev docs, Sept 2026).
5. `premium` (complex tier) SHALL be disabled by default and enabled only when a key is set; provider family (OpenAI-compatible or Anthropic), base URL and model name SHALL be configurable.
6. WHEN the preferred provider for a tier is unavailable THEN the router SHALL use the next available provider and log a fallback.
7. WHEN a provider errors, times out (configurable timeout) or returns an empty or very short answer THEN the router SHALL retry once one tier up and log the escalation.

## R4. Classifier

1. `data/labeled_prompts.csv` SHALL contain about 150 realistic prompts labelled simple/medium/complex.
2. Features: character length, word count, code markers, math markers, question type, reasoning keywords, multi-step cues, sentence count. Model: `StandardScaler` + `LogisticRegression`, saved to `models/classifier.joblib`.
3. `app/router/decision.py` SHALL hold the routing decision, comment every threshold and return tier, score, confidence and top contributing features. Low confidence SHALL route one tier up.
4. `scripts/train_classifier.py` SHALL print cross-validated accuracy and a confusion matrix.

## R5. Backend API

FastAPI on Python 3.11, SQLite via `sqlite3`, Pydantic validation, structured JSON logging, provider timeouts, CORS off by default.

Endpoints: `POST /route`, `GET /stats?range=24h|7d|30d`, `GET /logs` (pagination; filters tier, model, simulated, escalated), `GET /logs/{id}`, `GET /logs/export` (CSV), `GET /providers`, `POST /providers/test/{name}`, `GET /settings`, `PUT /settings`, `POST /simulate-traffic`, `GET /eval/latest`, `POST /eval/run`, `GET /health`.

1. `/stats` SHALL return spend by model, tier distribution, average and p95 latency, request count, escalations, fallbacks, savings vs always-premium and a time series.
2. API keys SHALL be stored in SQLite, never returned unmasked and never logged.
3. Prices SHALL live in one config file marked as estimates. The savings baseline SHALL be a hypothetical premium price per 1M tokens, explained in UI and README.
4. Token counts SHALL use provider-reported values when available, otherwise an estimate of 1 token per 4 characters, flagged as estimated.

## R6. Quality eval

1. `scripts/eval_router.py` and `POST /eval/run` SHALL run about 50 prompts through the router and through the best available provider directly, compare answers and store the result.
2. The comparison SHALL use an LLM judge when a real provider is available, otherwise a deterministic similarity check, and SHALL state which was used.
3. The result SHALL read "X% saved at Y% quality retained" and appear on the Overview page; with only the simulated provider it SHALL be labelled a simulated demonstration.

## R7. Frontend

Static HTML/CSS/vanilla JS served by FastAPI. No npm, build step, chart library or CSS framework.

1. Palette, fonts, sizes and flat style as specified by the product brief (dark warm palette, terracotta primary, Inter + JetBrains Mono with system fallbacks, Material Symbols with text fallback, no gradients/shadows/emoji).
2. Layout: 56px top bar, 256px sidebar with grouped nav and status box, control strip, content, footer notice strip.
3. Views: Overview, Playground, Request log (with detail drawer), Providers & settings.
4. Loading, empty and error states; keyboard-accessible controls; sufficient contrast; responsive to tablet width.

## R8. Packaging and quality

1. Pinned `requirements.txt`, `.env.example`, `.gitignore`, `Dockerfile`, `render.yaml` (Render shows why Ollama is unavailable).
2. pytest tests for the decision function, cost calculation, fallback and escalation, stats endpoint, settings masking and API smoke tests; all pass.
3. README with quick start, mermaid architecture, routing explanation, design decisions, enabling providers and an honest Limitations section.
