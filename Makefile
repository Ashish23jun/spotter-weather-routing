# One-command shortcuts. Run `make help` for the list.
SHELL := /bin/bash
-include .env
export

PY      := uv run --all-packages
API_DIR := apps/api
MANAGE  := $(PY) python $(API_DIR)/manage.py

.DEFAULT_GOAL := help
.PHONY: help setup dev api web test test-api test-web lint lint-api lint-web types types-api \
        types-web format client client-check build build-web docker check clean

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

setup: ## Install all Python and JS dependencies
	uv sync --all-packages
	pnpm install

dev: ## Run API (:8000) and web (:5173) together
	@trap 'kill 0' INT TERM; $(MAKE) --no-print-directory api & $(MAKE) --no-print-directory web & wait

api: ## Run the Django dev server
	DEBUG=$${DEBUG:-1} $(MANAGE) runserver 127.0.0.1:8000

web: ## Run the Vite dev server (proxies /api to :8000)
	pnpm --filter web dev

test: test-api test-web ## Run all tests
test-api:
	cd $(API_DIR) && $(PY) pytest --cov=src --cov-report=term-missing:skip-covered
test-web:
	pnpm --filter web test

lint: lint-api lint-web ## Lint and format-check everything
lint-api:
	$(PY) ruff check .
	$(PY) ruff format --check .
lint-web:
	pnpm --filter web lint
	pnpm format:check

types: types-api types-web ## Static type checks
types-api:
	cd $(API_DIR) && $(PY) mypy src
types-web:
	pnpm --filter web typecheck

format: ## Auto-format Python and JS/TS
	$(PY) ruff check --fix .
	$(PY) ruff format .
	pnpm format

client: ## Regenerate the TS API client from the Django OpenAPI schema
	DJANGO_SETTINGS_MODULE=config.settings_test $(MANAGE) spectacular --format openapi-json \
		--file packages/api-client/openapi.json --validate
	pnpm --filter @spotter/api-client generate
	pnpm exec prettier --write packages/api-client/openapi.json >/dev/null

client-check: client ## Fail if the generated client is out of date
	git diff --exit-code -- packages/api-client || \
		(echo "API client is stale: run 'make client' and commit the result." && exit 1)

build: build-web ## Production build of the web app, pre-compressed (gzip + Brotli) for WhiteNoise
	$(PY) python -m whitenoise.compress --quiet apps/web/dist
build-web: ## Production build of the web app only (no Python needed)
	pnpm --filter web build

docker: ## Build and run the production image on http://localhost:8000
	docker compose -f infra/docker-compose.yml up --build

check: lint types test ## Everything CI runs

clean: ## Remove build artifacts and tool caches
	git clean -fdX -- apps/web/dist apps/api/staticfiles .pytest_cache .mypy_cache .ruff_cache
