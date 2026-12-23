# SwitchOne container image.
# Build: docker build -t switchone .
# Run:   docker run --rm -p 8000:8000 switchone
FROM python:3.11-slim

LABEL org.opencontainers.image.title="SwitchOne" \
      org.opencontainers.image.description="SwitchOne: a cost-aware LLM router"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    SWITCHONE_HOST=0.0.0.0 \
    SWITCHONE_DB_PATH=/app/var/switchone.db

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app
COPY data ./data
COPY scripts ./scripts
COPY models ./models

# Train at build time so the model matches the installed scikit-learn exactly.
RUN python scripts/train_classifier.py \
    && useradd --create-home --uid 10001 switchone \
    && mkdir -p /app/var \
    && chown -R switchone:switchone /app/var /app/models

USER switchone

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8000\")}/health', timeout=4)"

# Render (and similar hosts) provide PORT; locally it defaults to 8000.
CMD ["sh", "-c", "exec uvicorn app.main:app --host \"$SWITCHONE_HOST\" --port \"${PORT:-8000}\" --log-level warning"]
