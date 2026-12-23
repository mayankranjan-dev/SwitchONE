# SwitchOne - Complete Project Context

## Project Overview

**SwitchOne** is a cost-aware LLM (Large Language Model) router built with FastAPI. It intelligently routes prompts to different LLM providers (Ollama, Gemini, Premium models) based on complexity classification to optimize costs while maintaining answer quality.

**Version**: 1.1.0  
**Python**: 3.11-3.13  
**License**: MIT

## Core Concept

SwitchOne uses a local scikit-learn classifier to score prompt complexity (simple/medium/complex) without calling any LLM. It then routes each prompt to the cheapest appropriate provider tier, with fallback and escalation logic for reliability.

### Three-Tier Architecture

1. **Simple Tier**: Ollama (llama3.2:1b) - Free, local execution
2. **Medium Tier**: Gemini (gemini-3.8-flash) - Free tier with rate limits
3. **Complex Tier**: Premium (user-configured) - OpenAI/Anthropic APIs (opt-in)

## Project Structure

```
SwitchOne/
├── app/
│   ├── __init__.py              # App name and version constants
│   ├── main.py                  # FastAPI app, lifespan management, middleware
│   ├── config.py                # Environment config, paths, .env loader
│   ├── db.py                    # SQLite database operations (requests, settings, evals)
│   ├── logging_setup.py         # JSON structured logging with secret redaction
│   ├── prices.py                # Price estimates (USD per 1M tokens)
│   ├── schemas.py               # Pydantic request/response models
│   ├── settings_store.py        # Settings with precedence: DB > env > defaults
│   │
│   ├── api/
│   │   ├── __init__.py
│   │   └── routes.py            # All HTTP endpoints
│   │
│   ├── classifier/
│   │   ├── __init__.py
│   │   ├── features.py          # 10 hand-built prompt features
│   │   └── model.py             # StandardScaler + LogisticRegression pipeline
│   │
│   ├── providers/
│   │   ├── __init__.py
│   │   ├── base.py              # Provider interface, rejection tracking, helpers
│   │   ├── ollama.py            # Ollama provider with probe caching
│   │   ├── gemini.py            # Google Gemini API provider
│   │   ├── premium.py           # OpenAI/Anthropic provider (user-configured)
│   │   ├── simulated.py         # Built-in simulated provider (always available)
│   │   ├── simulated_answers.py # Template answers for demo mode
│   │   └── registry.py          # Provider set builder and fallback ordering
│   │
│   ├── router/
│   │   ├── __init__.py
│   │   ├── decision.py          # Routing decision logic and thresholds
│   │   └── engine.py            # Provider selection, fallback, escalation, logging
│   │
│   ├── services/
│   │   ├── __init__.py
│   │   ├── costs.py             # Cost calculation utilities
│   │   ├── stats.py             # Aggregate statistics for dashboard
│   │   ├── traffic.py           # Sample traffic generation
│   │   └── evaluation.py        # Quality evaluation system
│   │
│   └── static/                  # Dashboard HTML/CSS/JS (vanilla, no build step)
│       ├── index.html
│       ├── css/
│       └── js/
│           └── views/
│
├── data/
│   ├── labeled_prompts.csv      # 150 hand-labeled prompts for training
│   ├── eval_prompts.txt         # 50 prompts for quality evaluation
│   └── sample_traffic.txt       # Sample prompts for demo seeding
│
├── models/
│   └── classifier.joblib        # Trained classifier (auto-generated)
│
├── scripts/
│   ├── train_classifier.py      # Train/retrain the classifier
│   └── eval_router.py           # Run quality evaluation
│
├── tests/                       # pytest test suite
│   ├── conftest.py
│   ├── test_api.py
│   ├── test_classifier.py
│   ├── test_costs.py
│   ├── test_db.py
│   ├── test_decision.py
│   ├── test_engine.py
│   ├── test_providers.py
│   ├── test_settings.py
│   └── test_stats.py
│
├── .env.example                 # Environment variable template
├── .gitignore
├── .pre-commit-config.yaml      # Pre-commit hooks configuration
├── Dockerfile                   # Container build
├── Makefile                     # Developer tasks (Unix)
├── pyproject.toml               # Project metadata, tool configs
├── README.md                    # User-facing documentation
├── render.yaml                  # Render.com deployment config
├── requirements.txt             # Pinned runtime dependencies
├── requirements-dev.txt         # Development dependencies
├── run.bat                      # Windows run script
├── run.sh                       # Unix run script
└── tasks.ps1                    # PowerShell task runner (Windows)
```

## Architecture Deep Dive

### 1. Routing Flow

```
User Prompt
    ↓
features.py → Extract 10 features (char length, code markers, etc.)
    ↓
classifier.joblib → Predict class probabilities (simple/medium/complex)
    ↓
decision.py → Apply thresholds, confidence bump (0.55 default)
    ↓
engine.py → Select provider (preferred → higher tiers → lower tiers → simulated)
    ↓
provider.generate() → Call LLM API
    ↓
If error/timeout/short answer → Escalate once (one tier up or next provider)
    ↓
db.py → Log to SQLite (request, costs, attempts)
    ↓
Return answer + routing details
```

### 2. Classifier Features (10 Total)

**From `app/classifier/features.py`:**

1. **char_length** - Log-scaled character count
2. **word_count** - Log-scaled word count
3. **code_markers** - Count of code/tech keywords and syntax
4. **math_markers** - Count of math expressions and keywords
5. **q_factual** - Binary: starts with factual question words (what/who/when)
6. **q_explain** - Binary: contains explanation requests
7. **q_task** - Binary: contains task/build verbs
8. **reasoning_keywords** - Count of analysis/reasoning terms
9. **multi_step_cues** - Count of sequential indicators (first/then, steps, etc.)
10. **sentence_count** - Number of sentences

### 3. Decision Logic

**From `app/router/decision.py`:**

- **Predicted class** → tier (simple/medium/complex)
- **Confidence check**: If probability < 0.55 (default), bump up one tier
- **Complexity score**: P(medium) × 0.5 + P(complex) × 1.0
- **Top features**: Return 3 features that contributed most to decision

**Thresholds (configurable):**
- `low_confidence_threshold`: 0.55 (bump up if below)
- `min_answer_chars`: 5 (escalate if answer shorter)

### 4. Provider System

**Base Provider Interface (`app/providers/base.py`):**
```python
class Provider(ABC):
    @abstractmethod
    async def available() -> bool

    @abstractmethod
    async def generate(prompt: str, max_tokens: int | None) -> GenerateResult

    @abstractmethod
    async def status() -> ProviderStatus

    async def test() -> dict
    async def test_model() -> dict
```

**Provider Features:**
- **Model rejection tracking**: Bad model names cached for 10 minutes
- **Availability caching**: Ollama probe results cached with background refresh
- **Error classification**: MODEL errors (wrong model name) vs ERROR (transient)

**Fallback Order (per tier):**
```python
simple:  ollama → gemini → premium → sim-small
medium:  gemini → premium → ollama → sim-mid
complex: premium → gemini → ollama → sim-large
```

### 5. Escalation & Fallback

**Fallback** (degradation):
- Preferred provider unavailable
- Try next available provider in same tier
- Model rejections (404, invalid model) don't use escalation

**Escalation** (upgrade):
- Provider fails, times out, or returns <5 chars
- Retry ONCE, one tier up
- At top tier, retry with next available provider
- Uses a different provider than the failed one

### 6. Database Schema

**SQLite with 3 tables:**

**requests** table (main log):
- Metadata: id, ts, source, prompt, answer
- Routing: tier, served_tier, classifier_tier, score, confidence, probabilities
- Provider: provider, model, simulated
- Performance: latency_ms, tokens_in, tokens_out
- Costs: est_cost, baseline_cost
- Flags: escalated, fallback_used, tokens_estimated
- Details: reasoning, top_features, features, attempts, error

**settings** table:
- key-value store for all configuration
- API keys stored in plain text locally

**evals** table:
- Quality evaluation results
- Method, judge, quality retained, savings percentage

**Schema version**: 2 (with migration support)

### 7. Cost Calculation

**From `app/prices.py` and `app/services/costs.py`:**

**Prices (USD per 1M tokens, estimates):**
```python
ollama:  $0.00 / $0.00   (local, free)
gemini:  $0.75 / $3.75   (paid tier list price)
premium: $3.00 / $15.00  (hypothetical, configurable)
```

**Cost formula:**
```
cost = (tokens_in × price_in + tokens_out × price_out) / 1,000,000
```

**Savings baseline:**
- Every request priced at premium rates
- Actual savings = baseline_cost - est_cost
- Savings % = (1 - actual/baseline) × 100

**Token estimation:**
- Providers report token counts when available
- Fallback: 1 token ≈ 4 characters
- Flagged as `tokens_estimated: true`

### 8. Settings System

**Precedence (highest to lowest):**
1. Saved in SQLite (via Settings page)
2. Environment variable (`SWITCHONE_*`)
3. Built-in default

**Settings categories:**

**Provider Config:**
- `ollama_url`, `ollama_model`
- `gemini_api_key`, `gemini_model`
- `premium_provider` (openai/anthropic)
- `premium_base_url`, `premium_model`, `premium_api_key`

**Routing Config:**
- `request_timeout_s` (default: 30)
- `low_confidence_threshold` (default: 0.55)
- `min_answer_chars` (default: 5)

**Cost Config:**
- `premium_price_in` (default: 3.00)
- `premium_price_out` (default: 15.00)

**Server Config:**
- `SWITCHONE_HOST` (default: 127.0.0.1)
- `SWITCHONE_PORT` (default: 8000)
- `SWITCHONE_DB_PATH` (default: switchone.db)
- `SWITCHONE_CORS_ORIGINS` (default: empty, CORS off)
- `SWITCHONE_ADMIN_TOKEN` (optional, protects PUT /settings)
- `SWITCHONE_LOG_LEVEL` (default: INFO)

### 9. API Endpoints

**Core Routing:**
- `POST /route` - Route a prompt, return answer + reasoning

**Stats & Logs:**
- `GET /stats?range=24h|7d|30d` - Aggregate statistics
- `GET /logs` - Paginated request log with filters
- `GET /logs/{id}` - Single request details
- `GET /logs/export` - CSV export

**Providers:**
- `GET /providers` - All provider statuses + routing plan
- `POST /providers/test/{name}` - Connection test
- `POST /providers/test-model/{name}` - Test specific model name

**Settings:**
- `GET /settings` - Current settings (keys masked)
- `PUT /settings` - Update settings (requires admin token if set)

**Traffic & Eval:**
- `POST /simulate-traffic` - Generate sample traffic
- `GET /eval/latest` - Latest evaluation results
- `POST /eval/run` - Start quality evaluation

**Health:**
- `GET /health` - Health check, version, classifier info

**Interactive docs**: http://localhost:8000/docs

### 10. Quality Evaluation

**From `app/services/evaluation.py`:**

**Process:**
1. Run 50 prompts from `data/eval_prompts.txt`
2. Get answers from router AND reference provider
3. Score each routed answer vs reference

**Reference provider (best available):**
1. Premium (if configured)
2. Gemini (if key set)
3. Ollama (if running)
4. sim-large (fallback)

**Judging methods:**
- **LLM judge**: Real provider scores 0-10 via prompt
- **Similarity**: Cosine similarity of content-word counts (simulated only)

**Result metrics:**
- Quality retained (0-100%)
- Savings percentage
- Routed cost vs baseline cost
- Method and judge used
- Labeled "simulated demo" if only simulated providers available

### 11. Simulated Provider

**Purpose**: Demo mode, always available, no network/keys needed

**Three models:**
- `sim-small` (simple tier)
- `sim-mid` (medium tier)
- `sim-large` (complex tier)

**Behavior:**
- Returns template answers from `simulated_answers.py`
- Latency grows with tier and answer length
- Deterministic (seeded from prompt hash)
- sim-small occasionally "gives up" (empty answer) → triggers escalation
- sim-mid occasionally raises simulated 503 error

**Clearly labeled:**
- Every response has `simulated: true`
- Dashboard warns when only simulated is available
- Eval results marked as "simulated demonstration"

### 12. First-Start Behavior

**When database is empty:**

1. **Seed sample traffic** (from `data/sample_traffic.txt`)
   - 50+ diverse prompts
   - Backdated over 30 days for chart shape
   - Marked `source: "seed"`

2. **Run quality eval** (background)
   - Tests routing quality immediately
   - Populates eval results on dashboard

**Controlled by**: `SWITCHONE_SEED_ON_START=1` (default)

### 13. Logging System

**Structured JSON logging** (`app/logging_setup.py`):

```json
{
  "ts": "2026-10-26T15:30:45.123Z",
  "level": "INFO",
  "app": "SwitchOne",
  "logger": "switchone.router",
  "event": "route.completed",
  "id": 42,
  "source": "api",
  "tier": "medium",
  "provider": "gemini",
  "latency_ms": 1250.5
}
```

**Features:**
- All sensitive values (API keys) automatically redacted
- Every request logged with routing details
- HTTP access logs (method, path, status, duration)
- Provider errors and rejections logged
- Bulk operations (seed, eval) at DEBUG level

### 14. Security Model

**Authentication:**
- No built-in user auth
- Designed for local/single-user use
- Run scripts bind to 127.0.0.1 only
- Optional `SWITCHONE_ADMIN_TOKEN` for PUT /settings

**API Key Storage:**
- Stored plain text in local SQLite
- Never returned unmasked in responses (shown as ••••xxxx)
- Never written to logs (redaction filter)
- Sent only in headers, never URL params

**HTTP Security Headers:**
- `X-Content-Type-Options: nosniff`
- `Referrer-Policy: no-referrer`
- `X-Frame-Options: DENY`
- Strict CSP (except /docs, /redoc for Swagger assets)

**CORS:**
- Off by default
- Enable via `SWITCHONE_CORS_ORIGINS`

### 15. Development Tools

**Makefile / tasks.ps1 targets:**
- `make install` - Install dependencies
- `make train` - Train classifier
- `make run` - Start dev server
- `make test` - Run pytest
- `make cov` - Coverage report (80% minimum)
- `make lint` - Ruff linting
- `make fmt` - Auto-fix with Ruff
- `make typecheck` - mypy type checking
- `make check` - Full CI suite (lint + type + test)
- `make hooks` - Install pre-commit hooks
- `make docker` - Build container
- `make clean` - Remove caches

**Pre-commit hooks** (`.pre-commit-config.yaml`):
- Ruff linting and formatting
- mypy type checking
- Runs on every commit

**Code quality:**
- Strict Ruff config with 30+ rules
- mypy in strict-ish mode
- 80%+ test coverage requirement
- Pytest with 9.1.1

### 16. Testing Strategy

**Test coverage (`tests/`):**
- `test_classifier.py` - Feature extraction, training, scoring
- `test_decision.py` - Routing decisions, confidence bumping
- `test_engine.py` - Provider selection, fallback, escalation
- `test_providers.py` - All provider implementations
- `test_costs.py` - Cost calculations
- `test_settings.py` - Settings precedence, masking
- `test_db.py` - Database operations, migrations
- `test_stats.py` - Statistics aggregation
- `test_api.py` - API endpoints, smoke tests

**Test utilities:**
- `conftest.py` - Fixtures for DB, providers, mock transport
- HTTP mocking via `httpx.MockTransport`
- Temporary databases for isolation
- First-start seeding tested

**Run tests:**
```bash
python -m pytest                    # All tests
python -m pytest --cov              # With coverage
python -m pytest -m "not slow"      # Skip slow tests
```

### 17. Deployment

**Local (development):**
```bash
# Windows
.\run.bat

# Unix/macOS
bash run.sh
```

**Docker:**
```bash
docker build -t switchone .
docker run --rm -p 8000:8000 switchone
```

**Render.com** (`render.yaml`):
- Docker web service
- Health check: GET /health
- Auto-generated admin token
- Free tier: no persistent disk (DB resets on deploy)
- Only simulated + Gemini work (no Ollama on Render)

**Environment variables:**
- See `.env.example` for all options
- Copy to `.env` for local overrides
- Render dashboard for hosted deployment

### 18. Data Files

**data/labeled_prompts.csv** (150 samples):
- Columns: prompt, label (simple/medium/complex)
- Hand-labeled training data
- 50 prompts per class
- Used for 5-fold cross-validation

**data/eval_prompts.txt** (50 prompts):
- One prompt per line
- Diverse complexity mix
- Used for quality evaluation
- Never in training set

**data/sample_traffic.txt**:
- Varied prompt set for demo seeding
- Covers all tiers and edge cases
- Generates realistic dashboard on first start

### 19. Model Training

**Classifier** (`scripts/train_classifier.py`):

**Pipeline:**
```python
StandardScaler() → LogisticRegression(
    C=1.0,
    class_weight='balanced',
    max_iter=2000,
    random_state=0
)
```

**Process:**
1. Load `data/labeled_prompts.csv`
2. Extract features (10 per prompt)
3. 5-fold cross-validation
4. Train on full dataset
5. Save to `models/classifier.joblib`

**Performance:**
- ~95% cross-validated accuracy on 150 samples
- Confusion matrix printed during training
- Feature coefficients logged

**Auto-retrain:**
- On first run if model missing
- If feature set changes
- If scikit-learn version changes

**Manual retrain:**
```bash
python scripts/train_classifier.py
```

### 20. Dependencies

**Runtime** (`requirements.txt`):
- fastapi==0.141.1
- uvicorn==0.54.0
- pydantic==2.13.5
- httpx==0.28.1
- numpy==2.3.5
- scikit-learn==1.9.1
- joblib==1.6.0

**Development** (`requirements-dev.txt`; pytest itself is in `requirements.txt`):
- pytest==9.1.1
- pytest-cov==7.1.0
- coverage==7.16.2
- ruff==0.16.9
- mypy==2.3.1
- pre-commit==4.6.2

**All versions pinned** for reproducible builds

### 21. Configuration Files

**.gitignore:**
- .venv/, venv/
- *.db (SQLite databases)
- .env (secrets)
- __pycache__, *.pyc
- .pytest_cache, .coverage
- models/ (generated)

**.editorconfig:**
- indent_style = space
- indent_size = 4 (Python), 2 (YAML/JSON)
- trim_trailing_whitespace = true
- insert_final_newline = true

**pyproject.toml:**
- Project metadata
- Tool configurations (pytest, coverage, ruff, mypy)
- Package data includes static/ files

### 22. Key Design Decisions

**Local classifier, not LLM:**
- Adds <1ms latency
- Zero cost
- Deterministic
- Trade-off: only surface features visible

**Logistic regression:**
- Fast training (<1 second)
- Explainable (feature contributions shown)
- Good enough accuracy
- vs embedding models: smaller, simpler, inspectable

**Low confidence bumps up, never down:**
- Conservative: waste cheap call rather than fail quality
- Bounds worst-case at 2 calls per request

**One escalation retry:**
- Balances reliability vs latency/cost
- Most failures are persistent (config errors)

**Simulated always present:**
- Works offline, zero-config
- Demo-able without accounts
- Every response clearly labeled

**SQLite with standard library:**
- No extra services
- Safe threading model (short connections)
- Portable (single file)

**Vanilla HTML/CSS/JS:**
- No npm, no build step
- Nothing to go stale
- Hand-written SVG charts

**CORS off by default:**
- Security: only localhost access
- Explicit opt-in for hosted deployments

### 23. Common Operations

**Add a new provider:**
1. Implement `Provider` interface in `app/providers/`
2. Add to `registry.py` REAL_PROVIDERS list
3. Update PREFERRED dict with tier mapping
4. Add settings fields to Settings dataclass
5. Update .env.example
6. Add tests

**Change routing thresholds:**
1. Edit defaults in `app/router/decision.py`
2. Or override via settings (UI or env var)
3. No retraining needed

**Retrain classifier:**
```bash
python scripts/train_classifier.py
```
- Updates `models/classifier.joblib`
- Prints confusion matrix and CV accuracy

**Run quality eval:**
```bash
python scripts/eval_router.py
# Or: POST /eval/run in UI/API
```

**Export request log:**
```bash
# Via API:
GET /logs/export?range=30d&tier=complex
# Downloads CSV with all fields
```

**Reset database:**
```bash
# Delete switchone.db
# Next start seeds fresh data
```

**Change premium model:**
1. Open http://localhost:8000
2. Navigate to Providers & Settings
3. Edit Premium model name
4. Click "Test model" to verify
5. Save settings

### 24. Troubleshooting

**Ollama not detected:**
- Check Ollama is running: `ollama list`
- Verify model installed: `ollama pull llama3.2:1b`
- Check URL in settings: default http://localhost:11434
- View reason in Providers page

**Gemini key rejected:**
- Verify key in Google AI Studio
- Check model name (letters, digits, `-._` only)
- Use "Test model" button to see exact error
- Free tier has rate limits

**Premium provider fails:**
- Check API family (openai vs anthropic)
- Verify base URL and model name
- Ensure key is valid
- Use "Test model" for provider's exact error

**Model rejected, skipped:**
- Provider returned 404 or model error
- Rejection cached 10 minutes
- Fix model name in settings
- Save settings to clear cache
- Or wait 10 minutes

**No savings shown:**
- Check premium price settings (baseline)
- Only routed requests show savings
- Seeded data is backdated for demo
- Filter by source != "seed" for real data

**Database locked:**
- SQLite WAL mode used for concurrency
- 10-second timeout on connections
- Should not occur in normal use
- Check disk space and permissions

### 25. Project Metrics

**Lines of code** (approximate):
- Python: ~5,000 lines (app + scripts + tests)
- JavaScript: ~1,500 lines (dashboard)
- HTML/CSS: ~800 lines
- Total: ~7,300 lines

**Test coverage**: 80%+ required

**Training data**: 150 labeled prompts

**Evaluation set**: 50 prompts

**API endpoints**: 18 total

**Provider implementations**: 4 (ollama, gemini, premium, simulated)

**Database tables**: 3 (requests, settings, evals)

**Classifier features**: 10

**Supported Python versions**: 3.11, 3.12, 3.13

### 26. Performance Characteristics

**Classifier latency**: <1ms per prompt

**Typical routing latencies:**
- Ollama (llama3.2:1b): 200-500ms
- Gemini (flash): 500-1500ms
- Premium (varies): 800-2000ms
- Simulated: Modeled (160-800ms base + per-token)

**Database operations**: All <10ms

**Concurrent requests**: Handled via FastAPI async + SQLite WAL mode

**Max prompt length**: 20,000 characters

**Dashboard refresh**: Real-time (no polling, load on demand)

### 27. License & Attribution

**License**: MIT

**Dependencies**: All open-source with permissive licenses
- FastAPI: MIT
- scikit-learn: BSD 3-Clause
- numpy: BSD 3-Clause
- httpx: BSD 3-Clause

**No external LLM dependencies** for core routing logic

### 28. Future Extension Points

**Pluggable architecture allows:**
- Additional provider implementations
- Custom classifier features
- Alternative cost models
- Different threshold strategies
- Multiple routing algorithms
- Custom evaluation metrics

**Well-tested interfaces:**
- Provider base class
- Feature extraction pipeline
- Decision function
- Cost calculation

**Configuration over code:**
- Most behavior tunable via settings
- No code changes for new models
- Thresholds adjustable at runtime

---

## Quick Reference Commands

### Setup
```bash
# Windows
.\run.bat

# Unix/macOS
bash run.sh

# Docker
docker build -t switchone . && docker run -p 8000:8000 switchone
```

### Development
```bash
# Install
make install   # or: pip install -r requirements.txt -r requirements-dev.txt

# Train
make train     # or: python scripts/train_classifier.py

# Test
make test      # or: python -m pytest
make cov       # or: python -m pytest --cov

# Lint/Format
make lint      # or: python -m ruff check .
make fmt       # or: python -m ruff check . --fix

# Type Check
make typecheck # or: python -m mypy

# Full CI
make check     # lint + typecheck + coverage
```

### Runtime
```bash
# Start server
make run       # or: uvicorn app.main:app --reload

# Eval
python scripts/eval_router.py

# Seed traffic
curl -X POST http://localhost:8000/simulate-traffic

# Export logs
curl "http://localhost:8000/logs/export?range=7d" -o logs.csv
```

### Environment Variables (optional)
```bash
SWITCHONE_HOST=127.0.0.1
SWITCHONE_PORT=8000
SWITCHONE_DB_PATH=switchone.db
SWITCHONE_OLLAMA_URL=http://localhost:11434
SWITCHONE_OLLAMA_MODEL=llama3.2:1b
SWITCHONE_GEMINI_API_KEY=your_key_here
SWITCHONE_GEMINI_MODEL=gemini-3.8-flash
SWITCHONE_PREMIUM_API_KEY=your_key_here
SWITCHONE_PREMIUM_PROVIDER=openai
SWITCHONE_PREMIUM_MODEL=gpt-5.5
SWITCHONE_LOG_LEVEL=INFO
```

---

## File-by-File Reference

### Core Application
- **app/main.py**: FastAPI app, lifespan (first-start seed), middleware, static files, exception handlers
- **app/config.py**: Paths, env loader, helper functions (db_path, cors_origins, etc.)
- **app/db.py**: SQLite schema, CRUD operations, migrations, connection management
- **app/logging_setup.py**: JSON formatter, secret redaction, structured logging
- **app/prices.py**: Price table (USD per 1M tokens), all estimates
- **app/schemas.py**: Pydantic models for API requests/responses
- **app/settings_store.py**: Settings with precedence, masking, validation

### API
- **app/api/routes.py**: All HTTP endpoints, request validation, response formatting

### Classifier
- **app/classifier/features.py**: 10 hand-built features, regex patterns, extraction logic
- **app/classifier/model.py**: Training, loading, scoring, top features, caching

### Providers
- **app/providers/base.py**: Provider interface, rejection tracking, helpers
- **app/providers/ollama.py**: Ollama implementation with probe caching
- **app/providers/gemini.py**: Google Gemini API implementation
- **app/providers/premium.py**: OpenAI/Anthropic implementation (dual-family)
- **app/providers/simulated.py**: Built-in simulated provider, deterministic behavior
- **app/providers/simulated_answers.py**: Template answers (large static table)
- **app/providers/registry.py**: Provider set builder, fallback ordering, tier mapping

### Router
- **app/router/decision.py**: Routing decision, thresholds, confidence bumping, scoring
- **app/router/engine.py**: Provider selection, fallback, escalation, retry, logging

### Services
- **app/services/costs.py**: Cost calculation utilities
- **app/services/stats.py**: Statistics aggregation, time-series bucketing, p95
- **app/services/traffic.py**: Sample traffic generation, seeding
- **app/services/evaluation.py**: Quality evaluation, LLM judge, similarity scoring

### Scripts
- **scripts/train_classifier.py**: Train/retrain classifier, print CV accuracy
- **scripts/eval_router.py**: Run quality evaluation from CLI

### Data
- **data/labeled_prompts.csv**: 150 labeled prompts (50 per class)
- **data/eval_prompts.txt**: 50 evaluation prompts
- **data/sample_traffic.txt**: Sample prompts for demo seeding

### Configuration
- **.env.example**: Environment variable template with all options
- **pyproject.toml**: Project metadata, tool configs (pytest, ruff, mypy, coverage)
- **.pre-commit-config.yaml**: Pre-commit hooks for linting/type-checking
- **.editorconfig**: Editor formatting rules
- **requirements.txt**: Pinned runtime dependencies
- **requirements-dev.txt**: Development dependencies

### Deployment
- **Dockerfile**: Container build with non-root user, healthcheck
- **render.yaml**: Render.com web service definition
- **Makefile**: Developer tasks for Unix/macOS
- **tasks.ps1**: PowerShell task runner for Windows
- **run.sh**: Unix startup script (create venv, install, train, run)
- **run.bat**: Windows startup script

### Tests
- **tests/conftest.py**: Pytest fixtures, mock transport, temp databases
- **tests/test_*.py**: Comprehensive test suite covering all modules

---

## Summary

SwitchOne is a production-ready, well-tested LLM router that intelligently balances cost and quality. It uses a local scikit-learn classifier to route prompts across three tiers (Ollama, Gemini, Premium) with sophisticated fallback and escalation logic. The system includes a complete dashboard, quality evaluation, and works offline via simulated providers. All configuration is managed through a Settings UI or environment variables, with comprehensive logging and cost tracking. The codebase is clean, typed, tested (80%+ coverage), and follows best practices with Ruff linting and mypy type checking.
