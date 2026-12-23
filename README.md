<div align="center">

# 💰 SwitchOne

### **Intelligent LLM Router with Cost Optimization**

*Route prompts to the cheapest suitable AI model based on complexity classification*

[![Python Version](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-blue)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.141.1-009688?logo=fastapi)](https://fastapi.tiangolo.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-000000.svg)](https://github.com/astral-sh/ruff)

[🚀 Quick Start](#-quick-start) • [📖 Documentation](#-system-architecture) • [🔌 API Reference](#-api-reference) • [🎯 Features](#-key-features)

---

</div>

## 📋 Table of Contents

- [Overview](#-overview)
- [Project Demo](#-project-demonstration)
- [Key Features](#-key-features)
- [System Architecture](#-system-architecture)
- [How Routing Works](#-how-routing-works)
- [Technology Stack](#-technology-stack)
- [Quick Start](#-quick-start)
- [Installation & Setup](#-installation--setup)
- [Environment Variables](#-environment-variables)
- [Provider Configuration](#-provider-configuration)
- [API Reference](#-api-reference)
- [Project Structure](#-project-structure)
- [Cost Calculation](#-cost-calculation--savings-baseline)
- [Quality Evaluation](#-quality-evaluation)
- [Deployment](#-deployment)
- [Testing](#-testing)
- [Design Decisions](#-design-decisions--trade-offs)
- [Security](#-security-considerations)
- [Limitations](#-limitations)
- [Troubleshooting](#-troubleshooting)
- [License](#-license)

---

## 🎯 Overview

**SwitchOne** is a cost-aware LLM router built with FastAPI that intelligently routes prompts to different AI model providers based on complexity classification. It optimizes costs by routing simple queries to free/local models and complex queries to premium models, while maintaining quality through automatic fallback and escalation mechanisms.

### **The Problem**

Using premium AI models (like GPT-4) for every query is expensive, but simple questions like "What is the capital of France?" don't need expensive models. Manual routing is tedious and error-prone.

### **The Solution**

SwitchOne uses a local **scikit-learn classifier** to instantly determine prompt complexity (without calling any LLM), then routes to the cheapest appropriate provider:

- **Simple queries** → Ollama (free, local)
- **Medium queries** → Gemini (free tier)  
- **Complex queries** → Premium models (opt-in)

### **Zero Configuration Mode**

SwitchOne runs **completely offline** with no API keys and no Ollama installation required. It includes a built-in simulated provider that returns clearly-labeled template responses, so you can explore every feature immediately.

---

## 🎬 Project Demonstration

<!--
PROJECT DEMO GIF: hidden until assets/project-demo.gif exists (see assets/README.md).
To show it, save the GIF as assets/project-demo.gif and move the two <p> blocks below out of this comment.

<p align="center">
  <img src="assets/project-demo.gif" alt="Demonstration of SwitchOne routing prompts to different LLM providers" width="900"/>
</p>

<p align="center">
  <em>End-to-end demonstration: Dashboard overview, prompt routing, cost tracking, and quality evaluation</em>
</p>
-->

**What the dashboard shows:**

- **Overview** — Real-time metrics, tier distribution, cost savings chart, quality evaluation results, provider status, and recent routing events
- **Playground** — Interactive prompt testing with routing decision explanation, model selection reasoning, cost breakdown, and latency metrics
- **Request Log** — Filterable table of all requests with detailed drawer showing classifier features and routing attempts
- **Providers & Settings** — Live provider status, model configuration, connection testing, and system settings

---

## ✨ Key Features

### 🧠 **Intelligent Routing**
- **Local ML classifier** scores prompt complexity in <1ms without calling any LLM
- **10 hand-crafted features** including length, code markers, math patterns, question types, and reasoning keywords
- **Confidence-based escalation** routes uncertain prompts to higher tiers automatically

### 💸 **Cost Optimization**
- **Three-tier pricing** optimizes spend by routing to the cheapest suitable model
- **Real-time cost tracking** shows spend by model, estimated vs. actual costs
- **Savings dashboard** compares against always-using-premium baseline
- **Conservative estimates** use paid-tier pricing even for free-tier usage

### 🔄 **Reliability & Fallback**
- **Automatic fallback** to alternative providers when preferred provider is unavailable
- **Smart escalation** retries failed requests one tier higher
- **Model rejection handling** skips providers that reject configured model names
- **Detailed attempt logging** tracks every fallback and escalation reason

### 📊 **Observability**
- **Interactive dashboard** with real-time metrics and visualizations (vanilla JS, no build step)
- **Request logging** with SQLite persistence, filtering, and CSV export
- **Quality evaluation** system with LLM-as-judge or similarity scoring
- **Provider status monitoring** shows availability, reasons, and routing plans

### 🎯 **Quality Assurance**
- **Automated evaluation** runs 50-prompt benchmark against reference provider
- **Quality retention metric** shows answer quality vs. cost savings tradeoff
- **LLM judge scoring** when real provider available (0-10 scale)
- **Similarity fallback** for offline/simulated-only deployments

### 🛠️ **Developer Experience**
- **One-command startup** with automatic venv creation, dependency installation, and classifier training
- **Zero-config demo mode** with simulated provider that works offline
- **Web-based configuration** for all providers (no file editing needed)
- **Live model testing** validates connection and model names before saving
- **Comprehensive API** with interactive OpenAPI docs at `/docs`

---

## 🏗️ System Architecture

```mermaid
flowchart TB
    subgraph Client["Client Layer"]
        UI[Web Dashboard<br/>HTML/CSS/JS]
        API_Client[External API Client]
    end

    subgraph API["FastAPI Application"]
        Routes[API Routes<br/>/route, /stats, /logs, /providers]
        Middleware[Middleware<br/>CORS, Logging, Security Headers]
    end

    subgraph Classification["Classification Engine"]
        Features[Feature Extractor<br/>10 features: length, code,<br/>math, question types]
        Classifier[ML Model<br/>StandardScaler +<br/>LogisticRegression]
        Decision[Decision Logic<br/>Tier, Score, Confidence]
    end

    subgraph Routing["Routing Engine"]
        Engine[Provider Selection<br/>Fallback + Escalation]
        Registry[Provider Registry<br/>Tier Mapping]
    end

    subgraph Providers["LLM Providers"]
        Ollama[Ollama<br/>llama3.2:1b<br/>Simple Tier]
        Gemini[Gemini<br/>gemini-3.8-flash<br/>Medium Tier]
        Premium[Premium<br/>GPT/Claude<br/>Complex Tier]
        Simulated[Simulated<br/>Template Responses<br/>All Tiers]
    end

    subgraph Storage["Data Layer"]
        DB[(SQLite Database<br/>requests, settings,<br/>evaluations)]
        Models[/Classifier Model<br/>classifier.joblib/]
        Data[/Training Data<br/>150 labeled prompts/]
    end

    subgraph Services["Services"]
        Stats[Statistics<br/>Aggregation]
        Costs[Cost Calculator]
        Eval[Quality Evaluator]
        Traffic[Traffic Simulator]
    end

    UI --> Routes
    API_Client --> Routes
    Routes --> Features
    Features --> Classifier
    Classifier --> Decision
    Decision --> Engine
    Engine --> Registry
    Registry --> Ollama
    Registry --> Gemini
    Registry --> Premium
    Registry --> Simulated
    Engine --> DB
    DB --> Stats
    Stats --> Routes
    Costs --> DB
    Eval --> DB
    Traffic --> Engine
    Models -.loads.-> Classifier
    Data -.trains.-> Models

    style Client fill:#e1f5ff
    style API fill:#fff3e0
    style Classification fill:#f3e5f5
    style Routing fill:#e8f5e9
    style Providers fill:#fff9c4
    style Storage fill:#fce4ec
    style Services fill:#f1f8e9
```

### **Data Flow**

1. **Request arrives** at FastAPI endpoint (`POST /route`)
2. **Feature extraction** computes 10 prompt characteristics in <1ms
3. **Classifier predicts** complexity tier with confidence score
4. **Decision logic** selects tier (escalates if confidence < 0.55)
5. **Engine selects provider** from preferred → fallback → escalation chain
6. **LLM call** is made with timeout and error handling
7. **Response logged** to SQLite with full routing decision details
8. **Statistics updated** for dashboard display
9. **Client receives** answer + routing metadata + cost breakdown

---

## 🔀 How Routing Works

### **1. Feature Extraction**

`app/classifier/features.py` computes **10 lightweight features** without calling any LLM:

| Feature | Description |
|---------|-------------|
| `log_char_len` | Log-scaled character count |
| `log_word_count` | Log-scaled word count |
| `has_code` | Presence of code markers (```, `function`, `class`, etc.) |
| `has_math` | Math symbols (=, +, ∑, integrals) or calculation keywords |
| `question_factual` | Question words suggesting factual answers (who, what, when, where) |
| `question_explanation` | Question words requiring explanation (why, how, explain) |
| `question_task` | Action verbs suggesting tasks (write, build, create, design) |
| `reasoning_keywords` | Presence of reasoning cues (analyze, compare, evaluate, argue) |
| `multi_step` | Multi-step indicators (step, first, then, finally) |
| `sentence_count` | Number of sentences in the prompt |

### **2. ML Classification**

A **StandardScaler + LogisticRegression** pipeline trained on 150 hand-labeled prompts:

- **Training data**: `data/labeled_prompts.csv` (50 simple, 50 medium, 50 complex)
- **Cross-validation**: 5-fold CV achieves ~95% accuracy on training set
- **Output**: Probability distribution across three tiers

### **3. Decision Logic**

`app/router/decision.py` determines the routing tier:

```python
tier = argmax(P(simple), P(medium), P(complex))
confidence = max(P(simple), P(medium), P(complex))
complexity_score = P(medium) * 0.5 + P(complex) * 1.0

if confidence < 0.55:
    tier = escalate_one_tier_up(tier)  # Low confidence → route higher
```

### **4. Provider Selection**

Each tier has a preferred provider with fallback chain:

| Tier | Preferred Provider | Fallback Chain | Simulated Stand-in |
|------|-------------------|----------------|-------------------|
| **Simple** | Ollama (llama3.2:1b) | Gemini → Premium → Simulated | sim-small |
| **Medium** | Gemini (gemini-3.8-flash) | Premium → Ollama → Simulated | sim-mid |
| **Complex** | Premium (user-configured) | Gemini → Ollama → Simulated | sim-large |

**Fallback Logic**:
- If preferred provider is **unavailable** → try next provider in chain
- If no real provider configured → use simulated (labeled, not counted as fallback)
- Fallback attempts are logged with reasons

### **5. Model Rejection Handling**

If a provider rejects the configured model name (HTTP 404/400):
- Error message is captured and displayed on Providers page
- Provider is skipped for **10 minutes** or until settings are updated
- Counts as fallback (not escalation) to avoid retry exhaustion

### **6. Escalation**

If a provider call **fails** (timeout, error, or <5 characters returned):
- **Retry once** at the next tier up
- At top tier → retry with next available provider in same tier
- Escalation reason logged for debugging

---

## 🛠️ Technology Stack

### **Backend**
- ![FastAPI](https://img.shields.io/badge/FastAPI-0.141.1-009688?logo=fastapi) Modern async web framework
- ![Python](https://img.shields.io/badge/Python-3.11%7C3.12%7C3.13-blue?logo=python) Type-safe Python with comprehensive testing
- ![Pydantic](https://img.shields.io/badge/Pydantic-2.13.5-e92063) Data validation and settings management
- ![Uvicorn](https://img.shields.io/badge/Uvicorn-0.54.0-4051B5) ASGI server with excellent performance

### **Machine Learning**
- ![scikit-learn](https://img.shields.io/badge/scikit--learn-1.9.1-F7931E?logo=scikit-learn) Classification pipeline (LogisticRegression)
- ![NumPy](https://img.shields.io/badge/NumPy-2.3.5-013243?logo=numpy) Numerical computing foundation
- ![SciPy](https://img.shields.io/badge/SciPy-1.16.3-8CAAE6?logo=scipy) Scientific computing and optimization
- ![Joblib](https://img.shields.io/badge/Joblib-1.6.0-lightgrey) Model serialization

### **Database & Storage**
- ![SQLite](https://img.shields.io/badge/SQLite-3-003B57?logo=sqlite) Zero-configuration embedded database
- Stores: request logs, settings, evaluation results
- Schema: requests, settings, evaluations tables with indexes

### **Frontend**
- **Vanilla JavaScript** (ES6 modules) — no build step required
- **HTML5 & CSS3** — responsive design with CSS Grid/Flexbox
- **Hand-crafted SVG charts** — time series visualization
- **No dependencies** — works offline after first load

### **LLM Providers**
- **Ollama** — Local model execution (llama3.2:1b for simple tier)
- **Google Gemini** — Cloud API (gemini-3.8-flash for medium tier)
- **OpenAI/Anthropic** — Premium models (opt-in for complex tier)
- **Simulated** — Built-in template provider (zero-config demo mode)

### **Development Tools**
- ![pytest](https://img.shields.io/badge/pytest-9.1.1-0A9EDC?logo=pytest) Comprehensive test suite (80%+ coverage)
- ![Ruff](https://img.shields.io/badge/Ruff-0.16.9-261230?logo=ruff) Lightning-fast linter and formatter
- ![mypy](https://img.shields.io/badge/mypy-1.10-blue) Static type checking
- ![pre-commit](https://img.shields.io/badge/pre--commit-enabled-brightgreen?logo=pre-commit) Git hooks for code quality

### **Deployment**
- ![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker) Non-root container with health checks
- ![Render](https://img.shields.io/badge/Render-deployable-46E3B7) One-click deploy with render.yaml blueprint
- **Local deployment** via `run.sh` (Unix) or `run.bat` (Windows)

---

## 🚀 Quick Start

### **Requirements**
- Python **3.11** or newer
- Internet access for **first run only** (to install packages)
- No API keys required for demo mode

### **Windows**

```bat
run.bat
```

### **macOS / Linux**

```bash
bash run.sh
```

### **What Happens**
1. Creates virtual environment (`.venv`)
2. Installs pinned dependencies from `requirements.txt`
3. Trains classifier if `models/classifier.joblib` is missing
4. Seeds demo traffic and runs quality evaluation (first start only)
5. Starts server on **http://localhost:8000**

### **Docker**

```bash
# Build the image
docker build -t switchone .

# Run the container
docker run --rm -p 8000:8000 switchone
```

### **Access the Dashboard**

Open **http://localhost:8000** in your browser to access:
- **Overview** dashboard with metrics and charts
- **Playground** for testing prompts interactively
- **Request Log** with filtering and export
- **Providers & Settings** for configuration

### **API Documentation**

Interactive OpenAPI docs: **http://localhost:8000/docs**

---

## 📦 Installation & Setup

### **1. Clone the Repository**

```bash
git clone https://github.com/yourusername/switchone.git
cd switchone
```

### **2. Create Virtual Environment**

```bash
# Windows
python -m venv .venv
.venv\Scripts\activate

# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate
```

### **3. Install Dependencies**

```bash
pip install -r requirements.txt
```

### **4. Train the Classifier**

```bash
python scripts/train_classifier.py
```

**Output** (abridged):
```
[SwitchOne] Training on 150 labelled prompts: {'simple': 50, 'medium': 50, 'complex': 50}
[SwitchOne] 5-fold cross-validated accuracy: 0.947 (+/- 0.034)
[SwitchOne] Saved model to models/classifier.joblib (scikit-learn 1.9.1)
```

### **5. Run the Server**

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### **6. (Optional) Enable Real Providers**

Navigate to **http://localhost:8000** → **Providers & Settings**:

- **Ollama**: Install from [ollama.com](https://ollama.com), run `ollama pull llama3.2:1b`
- **Gemini**: Get API key from [Google AI Studio](https://aistudio.google.com/app/apikey)
- **Premium**: Add OpenAI or Anthropic API key

---

## 🔐 Environment Variables

SwitchOne uses a **precedence chain**: Saved Settings > Environment Variables > Defaults

Create `.env` file (optional, all settings configurable via web UI):

```bash
# Server Configuration
SWITCHONE_HOST=127.0.0.1
SWITCHONE_PORT=8000
SWITCHONE_DB_PATH=switchone.db
SWITCHONE_SEED_ON_START=1
SWITCHONE_LOG_LEVEL=INFO

# Security
SWITCHONE_ADMIN_TOKEN=your-secret-token-here
SWITCHONE_CORS_ORIGINS=http://localhost:3000,https://yourapp.com

# Ollama (Simple Tier)
SWITCHONE_OLLAMA_URL=http://localhost:11434
SWITCHONE_OLLAMA_MODEL=llama3.2:1b

# Gemini (Medium Tier)
SWITCHONE_GEMINI_API_KEY=your-gemini-api-key
SWITCHONE_GEMINI_MODEL=gemini-3.8-flash

# Premium (Complex Tier - opt-in)
SWITCHONE_PREMIUM_PROVIDER=openai
SWITCHONE_PREMIUM_BASE_URL=https://api.openai.com/v1
SWITCHONE_PREMIUM_MODEL=gpt-5.5
SWITCHONE_PREMIUM_API_KEY=your-openai-api-key

# Routing Behavior
SWITCHONE_REQUEST_TIMEOUT_S=30
SWITCHONE_LOW_CONFIDENCE_THRESHOLD=0.55
SWITCHONE_MIN_ANSWER_CHARS=5

# Cost Baseline (for savings calculation)
SWITCHONE_PREMIUM_PRICE_IN=3.00
SWITCHONE_PREMIUM_PRICE_OUT=15.00
```

**Security Note**: Keys are stored in local SQLite database in **plain text**. The API only returns masked keys (last 4 characters).

---

## 🔌 Provider Configuration

### **Web-Based Configuration**

All providers can be configured through the **Providers & Settings** page (no file editing needed):

1. Navigate to **http://localhost:8000**
2. Click **Providers & Settings** tab
3. Configure each provider:
   - Edit **model name**, **base URL**, **API key**
   - Click **Test Connection** to verify availability
   - Click **Test Model** to send a test request
4. Click **Save Settings** to persist changes

### **Provider Details**

#### **1. Ollama (Simple Tier, Free)**

**Setup**:
```bash
# Install Ollama from https://ollama.com
# Download model
ollama pull llama3.2:1b

# Keep Ollama running
# SwitchOne auto-detects it at http://localhost:11434
```

**Configuration**:
- **URL**: `http://localhost:11434` (customizable)
- **Model**: `llama3.2:1b` (or any Ollama model)
- **Cost**: $0 (runs locally)

**Test**: Click "Test Connection" button in UI

---

#### **2. Gemini (Medium Tier, Free Tier)**

**Setup**:
1. Visit [Google AI Studio](https://aistudio.google.com/app/apikey)
2. Create API key
3. Paste into Gemini key field in Settings
4. Click **Save**

**Configuration**:
- **Model**: `gemini-3.8-flash` (or `gemini-3.8-pro`)
- **API Key**: Sent in `x-goog-api-key` header
- **Cost**: $0 (free tier) but priced conservatively at $0.75 in / $3.75 out per 1M tokens

**Test**: Click "Test Model" button to validate

---

#### **3. Premium (Complex Tier, Opt-in)**

**Supported Families**:
- **OpenAI-compatible** (OpenAI, Groq, Together AI, etc.)
- **Anthropic** (Claude models)

**Setup**:
1. Choose **Premium Provider** dropdown (openai or anthropic)
2. Confirm **Base URL** (auto-fills for selected family)
3. Set **Model Name** (e.g., `gpt-5.5` or `claude-opus-5-5`; confirm the current ID in the [OpenAI model list](https://platform.openai.com/docs/models) or [Anthropic model list](https://platform.claude.com/docs/en/docs/about-claude/models/all-models))
4. Paste **API Key**
5. Click **Save**

**Configuration**:
- **Provider**: `openai` or `anthropic`
- **Base URL**: Custom endpoints supported (e.g., Azure OpenAI)
- **Model**: Any compatible model name
- **Cost**: Variable (configured in `app/prices.py`)

**Behavior**: Premium is **disabled by default** until API key is saved. Complex prompts fall back to Gemini/Ollama until enabled.

**Test**: Click "Test Model" to validate before saving

---

## 📡 API Reference

### **Core Endpoints**

#### **POST /route**

Route a prompt to the appropriate LLM provider.

**Request**:
```json
{
  "prompt": "Explain quantum entanglement in simple terms",
  "source": "api"
}
```

**Response**:
```json
{
  "answer": "Quantum entanglement is a phenomenon where...",
  "model_used": "gemini-3.8-flash",
  "provider": "gemini",
  "tier": "medium",
  "served_tier": "medium",
  "classifier_tier": "simple",
  "confidence": 0.87,
  "score": 0.42,
  "reasoning": "Classified as medium (confidence 87%). Top features: question_explanation, log_word_count, sentence_count",
  "top_features": [
    {"name": "question_explanation", "value": 1.0, "coefficient": 0.65},
    {"name": "log_word_count", "value": 1.79, "coefficient": 0.42},
    {"name": "sentence_count", "value": 1.0, "coefficient": 0.31}
  ],
  "latency_ms": 1342.5,
  "tokens_in": 12,
  "tokens_out": 87,
  "tokens_estimated": false,
  "est_cost": 0.000348,
  "baseline_cost": 0.001485,
  "escalated": false,
  "fallback_used": false,
  "simulated": false,
  "request_id": 42
}
```

---

#### **GET /stats**

Retrieve aggregated statistics for the dashboard.

**Query Parameters**:
- `range`: `24h`, `7d`, `30d`, or `all` (default: `24h`)

**Response**:
```json
{
  "period": "24h",
  "total_requests": 156,
  "total_cost": 0.234,
  "total_savings": 1.876,
  "savings_percent": 88.9,
  "tier_distribution": {
    "simple": 78,
    "medium": 62,
    "complex": 16
  },
  "spend_by_model": [
    {"model": "llama3.2:1b", "cost": 0.0, "count": 78},
    {"model": "gemini-3.8-flash", "cost": 0.198, "count": 62},
    {"model": "gpt-5.5", "cost": 0.036, "count": 16}
  ],
  "avg_latency_ms": 876.3,
  "p95_latency_ms": 2341.2,
  "escalation_count": 3,
  "fallback_count": 1,
  "simulated_count": 0,
  "time_series": [...]
}
```

---

#### **GET /logs**

Retrieve paginated request logs with filtering.

**Query Parameters**:
- `page`: Page number (default: 1)
- `page_size`: Items per page (default: 25, max: 200)
- `tier`: Filter by tier (`simple`, `medium`, `complex`)
- `model`: Filter by model name
- `simulated`: Filter by simulated status (`true`/`false`)
- `escalated`: Filter by escalation (`true`/`false`)
- `range`: Time range (`24h`, `7d`, `30d`, `all`)

**Response**:
```json
{
  "items": [...],
  "page": 1,
  "page_size": 25,
  "total": 156,
  "pages": 7,
  "models": ["llama3.2:1b", "gemini-3.8-flash", "gpt-5.5", "sim-mid"]
}
```

---

#### **GET /logs/{id}**

Get detailed information for a single request.

**Response**:
```json
{
  "id": 42,
  "ts": 1698765432.123,
  "prompt": "Explain quantum entanglement...",
  "answer": "Quantum entanglement is...",
  "tier": "medium",
  "served_tier": "medium",
  "classifier_tier": "simple",
  "provider": "gemini",
  "model": "gemini-3.8-flash",
  "confidence": 0.87,
  "score": 0.42,
  "features": {
    "log_char_len": 3.14,
    "log_word_count": 1.79,
    "has_code": 0,
    "question_explanation": 1,
    ...
  },
  "attempts": [
    {
      "provider": "gemini",
      "model": "gemini-3.8-flash",
      "success": true,
      "latency_ms": 1342.5,
      "error": null
    }
  ],
  "latency_ms": 1342.5,
  "tokens_in": 12,
  "tokens_out": 87,
  "est_cost": 0.000348,
  "baseline_cost": 0.001485,
  "escalated": false,
  "fallback_used": false,
  "simulated": false
}
```

---

#### **GET /logs/export**

Export request logs as CSV.

**Query Parameters**: Same as `/logs`

**Response**: CSV file download

---

#### **GET /providers**

Get current provider status and routing configuration.

**Response**:
```json
{
  "providers": [
    {
      "name": "ollama",
      "available": true,
      "configured": true,
      "simulated": false,
      "model": "llama3.2:1b",
      "reason": null
    },
    {
      "name": "gemini",
      "available": true,
      "configured": true,
      "simulated": false,
      "model": "gemini-3.8-flash",
      "reason": null
    },
    {
      "name": "premium",
      "available": false,
      "configured": false,
      "simulated": false,
      "model": "",
      "reason": "API key not set"
    },
    {
      "name": "simulated",
      "available": true,
      "configured": true,
      "simulated": true,
      "model": "sim-large",
      "reason": null
    }
  ],
  "routing": [
    {
      "tier": "simple",
      "preferred": "ollama",
      "fallback_chain": ["gemini", "premium", "simulated"]
    },
    {
      "tier": "medium",
      "preferred": "gemini",
      "fallback_chain": ["premium", "ollama", "simulated"]
    },
    {
      "tier": "complex",
      "preferred": "premium",
      "fallback_chain": ["gemini", "ollama", "simulated"]
    }
  ],
  "notices": [],
  "only_simulated": false,
  "on_render": false,
  "p95_latency_ms_24h": 2341.2
}
```

---

#### **POST /providers/test/{name}**

Test connection to a specific provider (uses saved settings).

**Parameters**:
- `name`: Provider name (`ollama`, `gemini`, `premium`, `simulated`)

**Response**:
```json
{
  "name": "ollama",
  "available": true,
  "reason": "Connected to Ollama at http://localhost:11434"
}
```

---

#### **POST /providers/test-model/{name}**

Send a tiny test request to validate model configuration (can use unsaved settings).

**Request Body** (all fields optional):
```json
{
  "model": "llama3.2:1b",
  "url": "http://localhost:11434",
  "premium_provider": "openai",
  "api_key": "sk-..."
}
```

**Response**:
```json
{
  "name": "ollama",
  "model": "llama3.2:1b",
  "ok": true,
  "message": "Test successful: received 14 characters in 234ms",
  "status": 200,
  "provider_message": "success",
  "model_error": false,
  "latency_ms": 234.5
}
```

---

#### **GET /settings**

Retrieve current settings (API keys masked).

**Response**:
```json
{
  "ollama_url": "http://localhost:11434",
  "ollama_model": "llama3.2:1b",
  "gemini_api_key": "••••e7f8",
  "gemini_model": "gemini-3.8-flash",
  "premium_provider": "openai",
  "premium_base_url": "https://api.openai.com/v1",
  "premium_model": "gpt-5.5",
  "premium_api_key": "••••9a2b",
  "request_timeout_s": 30,
  "low_confidence_threshold": 0.55,
  "min_answer_chars": 5,
  "premium_price_in": 3.0,
  "premium_price_out": 15.0
}
```

---

#### **PUT /settings**

Update settings (partial updates supported).

**Headers** (when `SWITCHONE_ADMIN_TOKEN` is set):
- `X-Admin-Token`: Admin token value

**Request Body** (all fields optional):
```json
{
  "gemini_api_key": "new-key-here",
  "premium_model": "gpt-5.5-turbo"
}
```

**Response**:
```json
{
  "changed": ["gemini_api_key", "premium_model"],
  "settings": {...}
}
```

---

#### **POST /simulate-traffic**

Generate sample routing requests for testing.

**Request**:
```json
{
  "count": 20
}
```

**Response**:
```json
{
  "routed": 20,
  "simple": 8,
  "medium": 9,
  "complex": 3
}
```

---

#### **GET /eval/latest**

Get latest quality evaluation results.

**Response**:
```json
{
  "running": false,
  "latest": {
    "id": 5,
    "started_at": 1698765432.123,
    "completed_at": 1698765498.456,
    "status": "completed",
    "prompt_count": 50,
    "quality_percent": 94.3,
    "cost_savings_percent": 87.2,
    "reference_provider": "gemini",
    "judge_method": "llm",
    "simulated": false
  },
  "latest_finished": {...}
}
```

---

#### **POST /eval/run**

Start a background quality evaluation (returns immediately).

**Response** (202 Accepted):
```json
{
  "id": 6,
  "status": "running"
}
```

---

#### **GET /health**

Health check endpoint for monitoring.

**Response**:
```json
{
  "status": "ok",
  "app": "SwitchOne",
  "version": "1.1.0",
  "database": "ok",
  "requests_logged": 156,
  "classifier": {
    "samples": 150,
    "cv_accuracy": 0.947,
    "trained_at": "2024-01-15T10:30:00Z"
  },
  "seeding": false,
  "eval_running": false,
  "time": 1698765432.123
}
```

---

### **Interactive API Documentation**

- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

---

## 📂 Project Structure

```
SwitchOne/
├── app/
│   ├── __init__.py              # App name, version constants
│   ├── main.py                  # FastAPI app, lifespan, middleware
│   ├── config.py                # Environment config, paths, .env loader
│   ├── db.py                    # SQLite database operations
│   ├── logging_setup.py         # JSON structured logging (secrets redacted)
│   ├── prices.py                # Price estimates (USD per 1M tokens)
│   ├── schemas.py               # Pydantic request/response models
│   ├── settings_store.py        # Settings with precedence (DB > env > defaults)
│   │
│   ├── api/
│   │   ├── __init__.py
│   │   └── routes.py            # All HTTP endpoints
│   │
│   ├── classifier/
│   │   ├── __init__.py
│   │   ├── features.py          # 10 hand-crafted prompt features
│   │   └── model.py             # StandardScaler + LogisticRegression pipeline
│   │
│   ├── providers/
│   │   ├── __init__.py
│   │   ├── base.py              # Provider interface, rejection tracking
│   │   ├── ollama.py            # Ollama provider (probe caching)
│   │   ├── gemini.py            # Google Gemini API provider
│   │   ├── premium.py           # OpenAI/Anthropic provider (user-configured)
│   │   ├── simulated.py         # Built-in simulated provider (always available)
│   │   ├── simulated_answers.py # Template answers for demo mode
│   │   └── registry.py          # Provider set builder, fallback ordering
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
│   └── static/                  # Dashboard HTML/CSS/JS (vanilla, no build)
│       ├── index.html           # Single-page app entry point
│       ├── favicon.svg
│       ├── css/
│       │   └── app.css
│       └── js/
│           ├── app.js           # Hash router, top bar, sidebar status, notices
│           ├── util.js          # API calls, escaping, formatting, icons
│           ├── chart.js         # Inline SVG chart (requests and savings)
│           └── views/
│               ├── overview.js
│               ├── playground.js
│               ├── logs.js
│               └── settings.js  # Providers & settings page
│
├── data/
│   ├── labeled_prompts.csv      # 150 hand-labeled training prompts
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
│   ├── conftest.py              # Isolated temp database per test
│   ├── fakes.py                 # Fake providers for routing tests
│   ├── test_api.py
│   ├── test_costs.py
│   ├── test_decision.py
│   ├── test_migration.py
│   ├── test_models.py           # Model rejection and Test model
│   ├── test_routing.py          # Fallback and escalation
│   ├── test_settings.py
│   └── test_stats.py
│
├── .env.example                 # Environment variable template
├── .gitignore
├── .pre-commit-config.yaml      # Pre-commit hooks configuration
├── Dockerfile                   # Container image (trains the classifier at build time)
├── Makefile                     # Developer tasks (Unix)
├── tasks.ps1                    # Developer tasks (Windows PowerShell)
├── pyproject.toml               # Project metadata and tool configuration
├── render.yaml                  # Render.com deployment blueprint
├── requirements.txt             # Pinned runtime dependencies
├── requirements-dev.txt         # Development dependencies
├── run.sh                       # One-command startup (Unix)
├── run.bat                      # One-command startup (Windows)
├── README.md                    # This file
└── LICENSE                      # MIT License
```

---

## 💰 Cost Calculation & Savings Baseline

### **How Costs Are Calculated**

All prices are **estimates** stored in `app/prices.py` (USD per 1M tokens):

| Provider | Model | Input ($/1M) | Output ($/1M) | Notes |
|----------|-------|--------------|---------------|-------|
| **Ollama** | llama3.2:1b | $0.00 | $0.00 | Runs locally, truly free |
| **Gemini** | gemini-3.8-flash | $0.75 | $3.75 | Free tier is $0, but priced conservatively |
| **Premium** | gpt-5.5 (default) | $3.00 | $15.00 | Configurable baseline for savings |
| **Simulated** | sim-* | (matches tier) | (matches tier) | Priced like tier it represents |

### **Token Counting**

- **Provider-reported**: Used when provider returns `usage` object (Gemini, OpenAI, Anthropic)
- **Estimated**: `1 token ≈ 4 characters` when provider doesn't report (marked `tokens_estimated=true`)

### **Savings Baseline**

Savings are measured against a **hypothetical premium model** (configurable in Settings):

- **Default**: $3.00 input / $15.00 output per 1M tokens
- **Calculation**: For each request, SwitchOne prices the same tokens at the premium rate
- **Savings**: `baseline_cost - actual_cost`
- **Savings %**: `(1 - total_actual_cost / total_baseline_cost) × 100`

**Example**:

```
Simple prompt: 100 tokens in, 150 tokens out

Actual cost (Ollama):
  Input:  100 × $0.00 / 1M = $0.0000
  Output: 150 × $0.00 / 1M = $0.0000
  Total:  $0.0000

Baseline cost (Premium):
  Input:  100 × $3.00 / 1M = $0.0003
  Output: 150 × $15.00 / 1M = $0.0023
  Total:  $0.0026

Savings: $0.0026 (100%)
```

**Why Conservative Pricing?**

- Gemini free tier is $0, but priced at paid-tier rates to avoid overstating savings
- Real provider prices change frequently; estimates may drift
- Savings dashboard shows "estimated" labels

---

## 🎯 Quality Evaluation

### **Evaluation System**

`POST /eval/run` or `python scripts/eval_router.py` runs a benchmark:

1. **50 test prompts** from `data/eval_prompts.txt` are routed through SwitchOne
2. **Reference answers** are generated by the best available provider:
   - Premium (if configured) → Gemini → Ollama → sim-large
3. **Scoring**:
   - **LLM judge** (when real provider available): Reference provider scores each routed answer 0-10
   - **Similarity check** (offline/simulated): Cosine similarity over content-word counts
4. **Results**:
   - **Quality retention %**: Average score / 10 × 100
   - **Cost savings %**: Compared to using reference provider for all 50 prompts
   - **Method**: Stored and displayed (llm or similarity)

### **Evaluation Results**

Example output:
```
Quality Evaluation Complete
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Prompts:        50
Quality:        94.3% retained
Cost Savings:   87.2%
Reference:      gemini (gemini-3.8-flash)
Method:         llm
Simulated:      No
```

### **When Is It a Simulation?**

If **only the simulated provider** is available:
- Evaluation still runs to demonstrate the method
- Results are labeled `simulated=true`
- Should not be read as evidence of real quality

### **Interpreting Results**

- **High quality + high savings**: Classifier is routing effectively
- **Low quality**: Consider lowering `low_confidence_threshold` to route more prompts higher
- **Low savings**: Most prompts are complex, or classifier is over-cautious
- **LLM judge**: Only as good as the judging provider (Gemini may judge Gemini favorably)

---

## 🚢 Deployment

### **Local Deployment**

**Using the run scripts** (recommended):
```bash
# Windows
run.bat

# macOS / Linux
bash run.sh
```

**Manual deployment**:
```bash
# Activate virtual environment
source .venv/bin/activate  # Unix
.venv\Scripts\activate     # Windows

# Train classifier if needed
python scripts/train_classifier.py

# Start server
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

---

### **Docker Deployment**

**Build image**:
```bash
docker build -t switchone .
```

**Run container**:
```bash
# Basic
docker run --rm -p 8000:8000 switchone

# With environment variables
docker run --rm -p 8000:8000 \
  -e SWITCHONE_GEMINI_API_KEY=your-key \
  -e SWITCHONE_LOG_LEVEL=DEBUG \
  switchone

# With persistent database (volume mount)
docker run --rm -p 8000:8000 \
  -v $(pwd)/data:/app/var \
  switchone
```

**Docker Compose** (create `docker-compose.yml`):
```yaml
services:
  switchone:
    build: .
    ports:
      - "8000:8000"
    environment:
      - SWITCHONE_HOST=0.0.0.0
      - SWITCHONE_GEMINI_API_KEY=${GEMINI_API_KEY}
      - SWITCHONE_LOG_LEVEL=INFO
    volumes:
      - ./data:/app/var
    restart: unless-stopped
```

Then run:
```bash
docker-compose up -d
```

---

### **Render Deployment**

**One-Click Deploy**:

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy)

**Manual Deployment**:

1. Push repository to GitHub
2. In Render dashboard: **New** → **Blueprint**
3. Connect repository
4. Render reads `render.yaml` automatically
5. Set environment variables in Render dashboard:
   - `SWITCHONE_GEMINI_API_KEY` (optional)
   - `SWITCHONE_ADMIN_TOKEN` (auto-generated, find in Environment tab)
6. Deploy

**Render Limitations**:
- **No Ollama**: Render hosts don't have Ollama server (Providers page explains this)
- **No persistent disk** (free plan): SQLite database resets on each deploy
- **Works with**: Simulated provider (always) + Gemini (with key) + Premium (with key)

**Production Considerations**:
- Set `SWITCHONE_ADMIN_TOKEN` to protect `/settings` endpoint
- Use `SWITCHONE_CORS_ORIGINS` if dashboard is hosted separately
- Monitor logs via Render dashboard or logging integration

---

## 🧪 Testing

### **Run Full Test Suite**

```bash
# Windows
.venv\Scripts\python -m pytest

# macOS / Linux
.venv/bin/python -m pytest
```

### **Run with Coverage**

```bash
pytest --cov=app --cov-report=html --cov-report=term
```

**Coverage report**: Open `htmlcov/index.html` in browser

### **Run Specific Tests**

```bash
# Test routing decision logic
pytest tests/test_decision.py

# Test API endpoints
pytest tests/test_api.py

# Test fallback and escalation
pytest tests/test_routing.py

# Test with verbose output
pytest -v

# Test with markers
pytest -m "not slow"
```

### **Test Coverage**

The test suite achieves **80%+ coverage** and includes:

- ✅ Routing decision logic and confidence thresholds
- ✅ Provider selection, fallback, and escalation
- ✅ Cost calculation and baseline pricing
- ✅ Statistics aggregation and time series
- ✅ Settings masking and precedence
- ✅ API endpoints (route, logs, providers, settings)
- ✅ First-start seeding and evaluation
- ✅ Database operations and schema
- ✅ Classifier feature extraction

### **Pre-Commit Hooks**

Install the git hooks (pre-commit is in `requirements-dev.txt`):

```bash
pip install -r requirements-dev.txt
pre-commit install
pre-commit install --hook-type pre-push
```

On `git commit`:
- **File checks**: whitespace, line endings, large files, merge markers, private keys, JSON/TOML/YAML syntax
- **Ruff**: lint only (`ruff format` is not enforced)
- **mypy**: type checking

On `git push`:
- **pytest**: the full test suite

---

## 🤔 Design Decisions & Trade-offs

### **1. Local Classifier (Not LLM-Based)**

**Decision**: Use scikit-learn LogisticRegression instead of calling an LLM to classify prompts

**Pros**:
- ⚡ **<1ms classification** (no network latency)
- 💰 **$0 cost** (no API calls for routing decision)
- 🔒 **Privacy** (prompt never leaves your machine before routing)
- 🛠️ **Explainable** (feature contributions shown in dashboard)

**Cons**:
- 📉 **Limited accuracy** (only sees surface features like length, keywords)
- 🔧 **Requires training data** (150 hand-labeled prompts provided)
- 🚫 **Can't understand semantics** (e.g., "How do I build a React app?" looks simple by length but is complex)

---

### **2. Logistic Regression on Hand-Built Features**

**Decision**: Use 10 manually-crafted features instead of embeddings

**Pros**:
- 🔍 **Explainable features** (dashboard shows which features drove each decision)
- ⚡ **Fast training** (trains in ~1 second)
- 💾 **Tiny model** (classifier.joblib is <50KB)
- 🛠️ **Easy to extend** (add new features in `features.py`)

**Cons**:
- 📉 **Lower accuracy** than embedding-based models (but good enough at ~95% CV accuracy)
- 🔧 **Feature engineering required** (need domain knowledge to design features)

**Alternative Considered**: Sentence transformer embeddings → LogisticRegression
- **Would improve accuracy** but requires downloading a 100MB+ model
- **Harder to explain** (embedding dimensions don't map to human concepts)

---

### **3. Low Confidence Routes Up, Never Down**

**Decision**: If confidence < 0.55, escalate to next tier up (never down)

**Reasoning**:
- A wasted cheap call + escalation costs **more latency** than starting higher
- **Cost risk is bounded**: Simple → Medium costs ~$0.001 extra; better than 2× latency
- **Quality preserved**: Uncertain prompts get better models

**Tradeoff**: Slightly higher costs for medium-confidence prompts

---

### **4. One Escalation Retry (Not Unlimited)**

**Decision**: Retry failed calls once, one tier up

**Pros**:
- ⏱️ **Bounds worst-case latency** (max 2 provider calls per request)
- 💰 **Bounds worst-case cost** (max 2× expected cost)
- 🔄 **Handles transient failures** (timeout, rate limit, model error)

**Cons**:
- 🚫 **No retry at top tier** if premium also fails (returns error to client)
- 📉 **Doesn't retry same tier** (could retry Gemini → different Gemini endpoint)

**Why Not Unlimited Retries?**: Cascading failures could cause request pile-up and cost explosion

---

### **5. Simulated Provider Always Present**

**Decision**: Built-in simulated provider with template answers

**Pros**:
- 🌐 **Works offline** (zero-config demo mode)
- 🎓 **Onboarding** (new users see dashboard with data immediately)
- 🧪 **Testing** (can test routing logic without API keys)
- ☁️ **Free hosting** (works on Render free tier without Ollama)

**Cons**:
- 🤖 **Not real answers** (clearly labeled, not suitable for production)
- 📊 **Simulated eval** is demonstration only (not real quality evidence)

---

### **6. SQLite with Short-Lived Connections**

**Decision**: Use SQLite with standard `sqlite3` module, one connection per operation

**Pros**:
- 🔧 **Zero configuration** (no database server to run)
- 💾 **Single file** (easy backup/restore)
- 🧪 **Testable** (in-memory database for tests)
- ⚙️ **Safe from async issues** (short-lived connections avoid lock contention)

**Cons**:
- 📊 **Not for high concurrency** (SQLite write throughput limited)
- 🚫 **No distributed deployment** (database is local file)

**Alternative Considered**: PostgreSQL
- **Overkill for local dev tool** (adds deployment complexity)
- **Would scale better** for production multi-instance deployment

---

### **7. Plain HTML/CSS/JS (No Build Step)**

**Decision**: Vanilla JavaScript modules, no npm, no bundler

**Pros**:
- ⚡ **Instant startup** (no `npm install`, no build wait)
- 🔒 **No dependency rot** (no monthly `npm audit` vulnerabilities)
- 📦 **Smaller bundle** (hand-written = only what's needed)
- 🌐 **Works offline** (all assets served from `/static`)

**Cons**:
- 🔄 **More verbose code** (no JSX, no reactive framework)
- 🎨 **Manual DOM updates** (no virtual DOM diffing)
- 🧩 **Less composable** (no component library ecosystem)

**Alternative Considered**: React + Vite
- **Would improve DX** for complex UI features
- **Adds complexity** for a dashboard that updates every 30s

---

### **8. CORS Off by Default**

**Decision**: CORS middleware only enabled when `SWITCHONE_CORS_ORIGINS` is set

**Reasoning**:
- 🔒 **Secure local dev** (run scripts bind to 127.0.0.1, blocks external access)
- 🌐 **Opt-in for production** (set env var when deploying with separate frontend)

---

## 🔐 Security Considerations

### **⚠️ No Authentication**

- SwitchOne has **no user authentication** by default
- Designed to run on **your own machine** (`127.0.0.1` only)
- **Do not expose to the internet** without additional security measures

### **🔑 API Key Storage**

- Keys stored in **plain text** in local SQLite database (`switchone.db`)
- API only returns **masked keys** (last 4 characters: `••••e7f8`)
- Keys **never written to logs**
- **Recommendation**: Run on trusted machine, protect database file

### **🛡️ Admin Token Protection**

Set `SWITCHONE_ADMIN_TOKEN` to require authentication for `PUT /settings`:

```bash
export SWITCHONE_ADMIN_TOKEN=your-secret-token-here
```

Settings page will prompt for token when required. Render deployment auto-generates one.

### **🌐 CORS Configuration**

CORS is **disabled by default**. Enable for cross-origin requests:

```bash
export SWITCHONE_CORS_ORIGINS=https://yourfrontend.com,http://localhost:3000
```

### **🔒 Security Headers**

All responses include:
- `X-Content-Type-Options: nosniff`
- `Referrer-Policy: no-referrer`
- `X-Frame-Options: DENY`
- `Content-Security-Policy: default-src 'self'; ...`

### **🐳 Docker Security**

- Container runs as **non-root user** (`switchone`, UID 10001)
- Minimal attack surface (Python slim base image)
- Health check endpoint for monitoring

### **📝 Recommendations for Production**

1. **Add authentication** (reverse proxy with OAuth, VPN, etc.)
2. **Use HTTPS** (terminate TLS at reverse proxy or load balancer)
3. **Rotate API keys** regularly
4. **Monitor logs** for suspicious activity
5. **Restrict network access** (firewall rules, security groups)
6. **Encrypt database** at rest (disk encryption)
7. **Set `SWITCHONE_ADMIN_TOKEN`** for multi-user deployments

---

## ⚠️ Limitations

### **1. Classifier Accuracy**

- Trained on **150 hand-labeled prompts** (small dataset)
- Cross-validated accuracy (~95%) does **not guarantee** same accuracy on your traffic
- **Surface features only** (can't understand semantic complexity)
- **No context awareness** (each prompt classified independently)

**Mitigation**: Monitor routing decisions in dashboard, adjust `low_confidence_threshold` if needed

---

### **2. Simulated Provider**

- **Not a real model** (template answers, not AI-generated)
- Latency and failure behavior are **modeled, not measured**
- Evaluations with only simulated provider are **demonstrations, not evidence of quality**

**Mitigation**: Configure real providers (Ollama/Gemini/Premium) for production use

---

### **3. Cost Estimates**

- All prices in `app/prices.py` are **estimates** and **will drift** from real provider pricing
- Savings are measured against a **hypothetical premium price** (not your actual costs)
- Token counts are **estimated** (1 token ≈ 4 characters) when provider doesn't report them

**Mitigation**: Regularly update `app/prices.py` with current provider pricing

---

### **4. Quality Evaluation**

- **Similarity check** measures word overlap, **not correctness**
- **LLM judge** is only as good as the judging provider (Gemini judging Gemini may be biased)
- **50-prompt benchmark** may not represent your actual use case

**Mitigation**: Monitor real request quality, run custom evaluations with your prompts

---

### **5. API Keys in Plain Text**

- Keys stored in **plain text** in local SQLite database
- **Not encrypted at rest** (relies on OS-level security)

**Mitigation**: Protect database file, run on trusted machine, use environment variables for secrets

---

### **6. Premium Provider is Opt-In**

- Premium tier is **disabled by default** until API key is saved
- Complex prompts **fall back** to Gemini/Ollama by default
- May result in **quality degradation** for truly complex tasks before premium is configured

**Mitigation**: Configure premium provider early if you expect complex prompts

---

### **7. Seeded Demo Traffic**

- First-start seeding creates **backdated demo records** (spread over 30 days)
- Labeled `source=seed` but may be **confusing** if not noticed
- Should **not be read as real history**

**Mitigation**: Filter by `source != 'seed'` in logs, or clear database after setup

---

### **8. No Distributed Deployment**

- SQLite database is a **local file** (not suitable for multi-instance deployment)
- **No shared state** between multiple SwitchOne instances

**Mitigation**: Use PostgreSQL for production multi-instance deployment (requires code changes)

---

## 🔧 Troubleshooting

### **Problem: Ollama Provider Unavailable**

**Symptoms**:
- Dashboard shows: "Ollama is unavailable: Connection refused"
- Simple prompts fall back to Gemini or simulated

**Solutions**:
1. **Install Ollama**: Visit [ollama.com](https://ollama.com) and install
2. **Download model**: Run `ollama pull llama3.2:1b`
3. **Start Ollama**: Should start automatically; check with `ollama list`
4. **Check URL**: Default is `http://localhost:11434` (editable in Settings)
5. **Test connection**: Click "Test Connection" button in Providers page

**Still not working?**
- Check firewall settings
- Try `curl http://localhost:11434/api/tags` (should return JSON)
- Check Ollama logs: `ollama logs`

---

### **Problem: Gemini API Key Rejected**

**Symptoms**:
- Error: "API key not valid" or "403 Forbidden"
- Medium prompts fall back to Ollama or simulated

**Solutions**:
1. **Get new key**: Visit [Google AI Studio](https://aistudio.google.com/app/apikey)
2. **Check key format**: Should start with `AI...`
3. **Verify no spaces**: Trim whitespace before/after key
4. **Test model**: Click "Test Model" button after pasting key (before saving)
5. **Check quota**: Free tier has rate limits; wait a few minutes and retry

---

### **Problem: Premium Provider Model Not Found**

**Symptoms**:
- Error: "Model 'gpt-5' not found" (404)
- Complex prompts fall back to Gemini

**Solutions**:
1. **Check model name**: Copy an exact current ID from the provider's model list
   - OpenAI: for example, `gpt-5.5` ([model list](https://platform.openai.com/docs/models))
   - Anthropic: for example, `claude-opus-5-5` ([model list](https://platform.claude.com/docs/en/docs/about-claude/models/all-models))
2. **Verify provider selection**: Ensure correct family (openai vs anthropic)
3. **Check base URL**: Azure OpenAI uses different URL format
4. **Test model**: Click "Test Model" before saving settings
5. **Wait 10 minutes**: SwitchOne caches model rejections for 10min

---

### **Problem: Dashboard Shows No Data**

**Symptoms**:
- Empty charts, "No requests yet" message
- Fresh install

**Solutions**:
1. **Wait for seeding**: First start seeds demo traffic in background (takes ~30 seconds)
2. **Send test request**: Use Playground tab to route a prompt
3. **Simulate traffic**: Click "Simulate Traffic" button in Overview
4. **Check database**: Ensure `switchone.db` exists and is writable
5. **Check logs**: Server logs show "seeding sample traffic" message

---

### **Problem: High Latency**

**Symptoms**:
- Requests take >5 seconds
- P95 latency very high

**Solutions**:
1. **Check provider status**: Slow upstream providers affect latency
2. **Reduce timeout**: Lower `SWITCHONE_REQUEST_TIMEOUT_S` (default 30s)
3. **Use faster models**: Switch Gemini to `gemini-3.8-flash` (not `pro`)
4. **Check network**: Test provider APIs directly (`curl`)
5. **Monitor escalations**: Dashboard shows if escalations are common (2× latency)

---

### **Problem: Evaluation Stuck**

**Symptoms**:
- "Evaluation running" for >5 minutes
- Eval never completes

**Solutions**:
1. **Check provider availability**: Eval uses best available provider (premium → gemini → ollama)
2. **Restart server**: Eval state is in-memory (restart clears it)
3. **Check logs**: Server logs show eval progress and errors
4. **Run manually**: `python scripts/eval_router.py` (shows detailed output)

---

### **Problem: Docker Build Fails**

**Symptoms**:
- Error during `docker build`
- Classifier training fails

**Solutions**:
1. **Check Python version**: Base image uses Python 3.11
2. **Update requirements**: Ensure `requirements.txt` is compatible
3. **Check network**: Docker build needs internet access for `pip install`
4. **Increase memory**: Docker may need more RAM for scikit-learn
5. **Build without cache**: `docker build --no-cache -t switchone .`

---

### **Problem: Windows Run Script Fails**

**Symptoms**:
- `run.bat` exits with error
- Virtual environment not created

**Solutions**:
1. **Check Python version**: Need Python 3.11+ on PATH
2. **Install py launcher**: Run Python installer again, select "py launcher"
3. **Manual venv**: `python -m venv .venv` then `.venv\Scripts\activate`
4. **Check permissions**: Run as Administrator if needed
5. **Antivirus**: Some AVs block `.venv\Scripts\python.exe` (add exception)

---

### **Problem: CORS Errors in Browser**

**Symptoms**:
- Console shows "CORS policy blocked" error
- Dashboard can't load data from API

**Solutions**:
1. **Check origin**: Ensure dashboard URL matches allowed origins
2. **Set env var**: `export SWITCHONE_CORS_ORIGINS=http://localhost:3000`
3. **Use same port**: Serve dashboard from same host:port as API
4. **Check middleware**: CORS middleware only active when env var is set

---

### **Still Having Issues?**

1. **Check server logs**: Errors are logged with context
2. **Enable debug logging**: `export SWITCHONE_LOG_LEVEL=DEBUG`
3. **Run tests**: `pytest -v` (shows which components are failing)
4. **Check `/health` endpoint**: Shows database status, classifier info
5. **Open an issue**: [GitHub Issues](https://github.com/yourusername/switchone/issues)

---

## 📄 License

This project is licensed under the **MIT License**.

```
MIT License

Copyright (c) 2026 SwitchOne contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

See [LICENSE](LICENSE) file for full text.

---

## 🙏 Acknowledgements

SwitchOne is built with these excellent open-source projects:

- [FastAPI](https://fastapi.tiangolo.com/) — Modern web framework for APIs
- [scikit-learn](https://scikit-learn.org/) — Machine learning library
- [Ollama](https://ollama.com/) — Run large language models locally
- [Google Gemini](https://ai.google.dev/) — Powerful AI models with free tier
- [Uvicorn](https://www.uvicorn.org/) — Lightning-fast ASGI server

---

<div align="center">

**Built with ❤️ by the SwitchOne community**

[⭐ Star on GitHub](https://github.com/yourusername/switchone) • [🐛 Report Bug](https://github.com/yourusername/switchone/issues) • [💡 Request Feature](https://github.com/yourusername/switchone/issues)

</div>
