# syntax=docker/dockerfile:1

# Stage 1: Build the WCAG 2.2 AA React + TypeScript SPA bundle
FROM node:24-slim AS frontend-builder

WORKDIR /build/frontend

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY frontend/ ./
RUN npm run build

# Stage 2: Hardened minimal Python 3.12 runtime serving API + SPA on a single origin
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app/backend:/app \
    APP_ENV=production \
    HOST=0.0.0.0 \
    PORT=8080 \
    DATABASE_URL=sqlite:////app/data/medflow.db \
    TRUST_PROXY_HEADERS=true

WORKDIR /app

# Install pinned production Python dependencies only
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

# Copy backend application, deterministic seeder, Cloud Run entrypoint, and built SPA
COPY backend/app ./backend/app
COPY scripts/__init__.py scripts/seed.py scripts/cloudrun_entrypoint.py ./scripts/
COPY --from=frontend-builder /build/frontend/dist ./frontend/dist

# Run as an unprivileged system user with a dedicated writable SQLite directory
RUN addgroup --system --gid 10001 medflow \
    && adduser --system --uid 10001 --ingroup medflow --no-create-home medflow \
    && mkdir -p /app/data \
    && chown -R medflow:medflow /app/data \
    && chmod 750 /app/data

USER medflow

EXPOSE 8080

ENTRYPOINT ["python", "-m", "scripts.cloudrun_entrypoint"]
