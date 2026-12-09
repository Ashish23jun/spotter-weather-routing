# syntax=docker/dockerfile:1
# One production image (design doc §18): Node builds the web app, then a slim Python image runs
# Django under Gunicorn and serves the built app with WhiteNoise from the same origin.
# Build from the repository root:  docker build -f infra/docker/Dockerfile .

# --- Stage 1: the web app -------------------------------------------------------------------
FROM node:24-slim AS web
WORKDIR /repo
RUN corepack enable
# Manifests first, so the dependency layer is reused until a lockfile changes.
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY apps/web/package.json apps/web/
COPY packages/api-client/package.json packages/api-client/
RUN pnpm install --frozen-lockfile --filter web...
COPY packages/api-client packages/api-client
COPY apps/web apps/web
# Read by Vite at build time (.env.example).
ARG VITE_MAP_STYLE_BASE_URL=https://tiles.openfreemap.org/styles
ENV VITE_MAP_STYLE_BASE_URL=${VITE_MAP_STYLE_BASE_URL}
RUN pnpm --filter web build

# --- Stage 2: the Python runtime ------------------------------------------------------------
FROM python:3.12-slim AS runtime
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH=/opt/venv/bin:$PATH
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY apps/api/pyproject.toml apps/api/
RUN uv sync --locked --no-dev --all-packages
COPY apps/api apps/api
COPY --from=web /repo/apps/web/dist apps/web/dist
# Pre-compress the assets (gzip + Brotli) so WhiteNoise never compresses per request.
RUN python -m whitenoise.compress --quiet apps/web/dist \
    && mkdir -p apps/api/staticfiles  # STATIC_ROOT: no Django static files, but it must exist

RUN useradd --system --uid 10001 app
USER app
ENV PORT=8000
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/api/v1/health/', timeout=4)"

# 2 workers × 4 threads (§11.3): requests wait on upstream APIs, so threads do the work.
# A plan can take most of a minute on a cold cache (forecasts for every checkpoint).
CMD ["sh", "-c", "exec gunicorn config.wsgi --chdir apps/api/src --bind 0.0.0.0:${PORT} --workers 2 --threads 4 --worker-class gthread --timeout 120 --access-logfile -"]
