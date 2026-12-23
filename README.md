<div align="center">
  <img src="assets/switchone-banner.svg" alt="SwitchONE — cost-aware LLM routing" width="100%" />

  <p><strong>Classify locally. Route intelligently. Track every request.</strong></p>

  ![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
  ![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white)
  ![scikit-learn](https://img.shields.io/badge/ML-scikit--learn-F7931E?logo=scikitlearn&logoColor=white)
  ![SQLite](https://img.shields.io/badge/Storage-SQLite-003B57?logo=sqlite&logoColor=white)
  ![MIT License](https://img.shields.io/badge/License-MIT-yellow.svg)

  [Quick start](#quick-start) · [How it works](#how-it-works) · [Features](#features) · [API](#api) · [Configuration](#configuration)
</div>

---

## What is SwitchONE?

**SwitchONE** is a cost-aware router for large language model (LLM) requests. It uses a local machine-learning classifier to estimate prompt complexity and choose an appropriate provider tier, rather than sending every prompt to an expensive model.

Built with **FastAPI**, **scikit-learn**, and **SQLite**, it includes a browser dashboard for testing prompts, inspecting routing decisions, and reviewing usage and cost estimates.

You can explore the app without API keys using its built-in **simulated provider**. Simulated replies are templates for demonstration, not output from a real LLM.

## How it works

```mermaid
flowchart TD
    A["Prompt"] --> B["Local feature extraction"]
    B --> C["Complexity classifier"]
    C --> D{"Routing tier"}
    D -->|"Simple"| E["Ollama · local"]
    D -->|"Medium"| F["Gemini · cloud"]
    D -->|"Complex"| G["Optional premium provider"]
    E --> H["Fallback / escalation"]
    F --> H
    G --> H
    H --> I["Response + routing details"]
    I --> J[("SQLite request history")]
    J --> K["Dashboard and cost metrics"]
```

The classifier checks lightweight prompt features such as length, code and maths markers, question patterns, and reasoning-related terms. It estimates whether a request is **simple**, **medium**, or **complex**. The router then selects a configured provider and can fall back or escalate when a request cannot be completed.

## Provider tiers

| Tier | Default provider | Intended use |
|---|---|---|
| **Simple** | Ollama | Local inference for lighter prompts |
| **Medium** | Google Gemini | Cloud inference for moderately involved prompts |
| **Complex** | Configurable premium provider | Optional higher-capability model |
| **Demo / fallback** | Simulated provider | Template responses when real providers are not configured or available |

Provider and model names can be changed in the application settings. Availability, pricing, rate limits, and API access depend on the provider account and model selected.

## Features

- **Local complexity classification** — scores prompt complexity without an LLM classification call.
- **Tier-based routing** — selects a provider based on the estimated complexity.
- **Fallback and escalation** — can try another provider when a request fails or a provider is unavailable.
- **Interactive dashboard** — overview metrics, prompt playground, request history, and provider settings.
- **Cost visibility** — estimated request costs and comparison with an always-premium baseline.
- **Request history** — SQLite-backed logs, filters, detailed request views, and CSV export.
- **Quality evaluation** — benchmark utilities to inspect quality and cost trade-offs.
- **Demo mode** — run and explore the interface without configuring live model providers.

## Quick start

### Requirements

- Python **3.11 or newer**
- Internet access for the initial dependency installation
- No API key is needed for simulated demo mode

### Windows

```powershell
git clone https://github.com/mayankranjan-dev/SwitchONE.git
cd SwitchONE
.\run.bat
```

### macOS / Linux

```bash
git clone https://github.com/mayankranjan-dev/SwitchONE.git
cd SwitchONE
bash run.sh
```

The startup scripts create a virtual environment, install the pinned runtime dependencies, train the classifier if its model file is missing, and start the server. The first start may also seed sample traffic and launch the quality evaluation workflow.

Open the app:

| Page | URL |
|---|---|
| Dashboard | <http://localhost:8000> |
| Interactive API docs | <http://localhost:8000/docs> |
| ReDoc | <http://localhost:8000/redoc> |
| Health check | <http://localhost:8000/health> |

### Manual setup

```bash
python -m venv .venv

# Windows PowerShell
.venv\Scripts\Activate.ps1

# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
python scripts/train_classifier.py
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## Configure real providers

Start in simulated mode, then open **Providers & Settings** in the dashboard:

1. Open <http://localhost:8000>.
2. Select **Providers & Settings**.
3. Enter the provider URL, model name, and API key where required.
4. Use **Test Connection** or **Test Model** to check the configuration.
5. Save the settings.

Provider setup:

- [Ollama](https://ollama.com/) — install Ollama and pull a model, for example `llama3.2:1b`.
- [Google AI Studio](https://aistudio.google.com/app/apikey) — create a Gemini API key.
- [OpenAI models](https://platform.openai.com/docs/models) and [Anthropic models](https://docs.anthropic.com/en/docs/about-claude/models) — check model identifiers supported by your account.

See [`.env.example`](.env.example) for environment configuration. Saved settings take precedence over environment variables, which take precedence over defaults.

> **Security note:** Provider keys are stored in the local SQLite database in plain text, although API responses mask key values. Do not use real secrets in environments you do not control. Never commit your `.env` file or database.

## API

The interactive endpoint list and request/response schemas are available at `/docs`.

| Endpoint | Purpose |
|---|---|
| `POST /route` | Classify and route a prompt |
| `GET /stats` | Aggregate usage and cost statistics |
| `GET /logs` | Browse filtered request history |
| `GET /logs/{id}` | Inspect a request and its provider attempts |
| `GET /logs/export` | Export request history as CSV |
| `GET /providers` | Read provider availability and routing configuration |
| `GET /settings` · `PUT /settings` | Read or update application settings |
| `GET /health` | Health check |
| `GET /eval/latest` · `POST /eval/run` | Read or start a quality evaluation |

Example:

```bash
curl -X POST http://localhost:8000/route \
  -H "Content-Type: application/json" \
  -d '{"prompt":"Explain binary search with a Python example."}'
```

## Configuration

Common environment variables:

| Variable | Purpose |
|---|---|
| `SWITCHONE_HOST` / `SWITCHONE_PORT` | Server host and port |
| `SWITCHONE_DB_PATH` | SQLite database path |
| `SWITCHONE_SEED_ON_START` | Seed sample traffic on an empty database |
| `SWITCHONE_LOG_LEVEL` | Application log level |
| `SWITCHONE_ADMIN_TOKEN` | Protect administrative settings updates |
| `SWITCHONE_CORS_ORIGINS` | Comma-separated allowed browser origins |
| `SWITCHONE_API_TOKEN` | Optional API request authentication |
| `SWITCHONE_RATE_LIMIT` | Optional request rate limit |
| `SWITCHONE_TRUST_PROXY` | Trust forwarded client IP headers behind a trusted proxy |

Provider keys and model choices can also be configured from the dashboard. Keep `.env` files, database files, and credentials private.

## Docker

```bash
docker build -t switchone .
docker run --rm -p 8000:8000 switchone
```

Then visit <http://localhost:8000>.

A Render Blueprint is included in `render.yaml`. The Render free plan has no persistent disk by default, so SQLite history and saved settings can be lost on redeploy. Configure persistent storage for data that must be retained.

## Development and tests

Install the development dependencies and run the test suite:

```bash
pip install -r requirements-dev.txt
pytest
```

Train the classifier manually when needed:

```bash
python scripts/train_classifier.py
```

## Project layout

```text
SwitchONE/
├── app/
│   ├── api/           # FastAPI routes
│   ├── classifier/    # Prompt features and ML classifier
│   ├── providers/     # Ollama, Gemini, premium, and simulated providers
│   ├── router/        # Tier selection, fallback, and escalation
│   ├── services/      # Costs, statistics, traffic, and evaluation
│   └── static/        # Dashboard HTML, CSS, and JavaScript
├── assets/            # Project visuals
├── data/              # Labeled prompts and evaluation data
├── models/            # Trained classifier artifact
├── scripts/           # Training and utility scripts
├── tests/             # Automated tests
├── Dockerfile
├── render.yaml
├── requirements.txt
├── run.bat
├── run.sh
└── README.md
```

## Notes and limitations

- Cost and savings figures are estimates based on configured pricing assumptions, not provider invoices.
- Live requests require valid provider credentials, network access, and supported model identifiers.
- Simulated responses are templates for demonstration, not real model output.
- The classifier is a routing signal, not a guarantee that a selected model will produce the best answer.

## License

This project is licensed under the [MIT License](LICENSE).
