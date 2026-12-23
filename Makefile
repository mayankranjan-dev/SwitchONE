# SwitchOne developer tasks (macOS / Linux). Windows users: use .\tasks.ps1 <task>.
# Every task runs inside the project virtualenv at .venv.

PYTHON ?= python3
VENV   := .venv
BIN    := $(VENV)/bin
PY     := $(BIN)/python
PORT   ?= 8000

.DEFAULT_GOAL := help
.PHONY: help venv install train run test cov lint fmt typecheck check hooks docker docker-run clean

help: ## Show this help
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) \
		| awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

venv: ## Create the virtualenv
	@test -d $(VENV) || $(PYTHON) -m venv $(VENV)

install: venv ## Install runtime and dev dependencies
	$(PY) -m pip install --upgrade pip
	$(PY) -m pip install -r requirements.txt -r requirements-dev.txt

train: ## Train the prompt-complexity classifier
	$(PY) scripts/train_classifier.py

run: ## Start the dev server on $(PORT)
	$(BIN)/uvicorn app.main:app --host 127.0.0.1 --port $(PORT) --reload

test: ## Run the test suite
	$(PY) -m pytest

cov: ## Run tests with a coverage report and the 80% gate
	$(PY) -m pytest --cov --cov-report=term-missing --cov-report=xml

lint: ## Lint with ruff
	$(PY) -m ruff check .

fmt: ## Auto-fix what ruff can fix
	$(PY) -m ruff check . --fix

typecheck: ## Static type check with mypy
	$(PY) -m mypy

check: lint typecheck cov ## Everything CI runs

hooks: ## Install the git pre-commit and pre-push hooks
	$(BIN)/pre-commit install
	$(BIN)/pre-commit install --hook-type pre-push

docker: ## Build the container image
	docker build -t switchone:local .

docker-run: ## Run the container on $(PORT)
	docker run --rm -p $(PORT):8000 switchone:local

clean: ## Remove caches and build artefacts
	rm -rf .pytest_cache .ruff_cache .mypy_cache htmlcov .coverage coverage.xml build dist *.egg-info
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
