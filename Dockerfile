# syntax=docker/dockerfile:1

# ============================================================================
# Base stage: shared runtime foundation
# ============================================================================
FROM python:3.13-alpine AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH"

WORKDIR /app

# Non-root application user
RUN addgroup -S app && adduser -S app -G app

# ============================================================================
# Builder stage: install production dependencies into a venv
# ============================================================================
FROM base AS builder

RUN apk add --no-cache build-base \
    && python -m venv /opt/venv \
    && /opt/venv/bin/pip install --upgrade pip

COPY requirements.txt .
RUN /opt/venv/bin/pip install --no-cache-dir -r requirements.txt

# Dev-builder: adds dev/test dependencies on top of the prod venv
FROM builder AS builder-dev

COPY requirements.dev.txt .
RUN /opt/venv/bin/pip install --no-cache-dir -r requirements.dev.txt

# ============================================================================
# Production image (default target)
# ============================================================================
FROM base AS prod

COPY --from=builder /opt/venv /opt/venv
COPY . .

RUN mkdir -p /app/logs /app/staticfiles /app/media \
    && chown -R app:app /app

USER app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD wget -qO- http://127.0.0.1:8000/api/v1/schema/ > /dev/null || exit 1

CMD ["gunicorn", "erSathi.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3"]

# ============================================================================
# Development image (target: dev) — prod image plus dev tooling
# ============================================================================
FROM prod AS dev

USER root
RUN apk add --no-cache postgresql-client

# Swap in the venv that includes dev dependencies (debug toolbar, pytest, ...)
COPY --from=builder-dev /opt/venv /opt/venv

USER app

CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
