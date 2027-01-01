# Common development tasks. Run `make help` for a list.
COMPOSE := docker compose -f deploy/compose.yaml

.PHONY: help install dev dev-backend dev-frontend test test-backend test-frontend e2e docs \
        demo test-demo lint-demo \
        coverage lint lint-backend lint-frontend format api-types build image up down \
        test-image packages test-packages lint-shell

help: ## Show this help
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-15s %s\n", $$1, $$2}'

install: ## Install backend and frontend dependencies
	cd backend && uv sync
	cd frontend && npm ci

dev: ## Run backend and frontend dev servers (needs PostgreSQL, see README)
	$(MAKE) -j2 dev-backend dev-frontend

dev-backend: ## Run the API with auto-reload on http://127.0.0.1:8000
	cd backend && uv run uvicorn folianto.app:create_app --factory --reload

dev-frontend: ## Run the frontend dev server on http://127.0.0.1:5173
	cd frontend && npm run dev

test: test-backend test-frontend ## Run all tests

test-backend:
	cd backend && uv run pytest

test-frontend:
	cd frontend && npm test

docs: ## Build the documentation site into site/ (MkDocs Material, with the API reference)
	cd backend && uv run folianto openapi > ../docs/openapi.json
	cd backend && uv run --group docs mkdocs build --strict -f ../mkdocs.yml

e2e: ## Run the Playwright smoke test (needs an empty database named *_e2e, see CONTRIBUTING.md)
	cd frontend && npm run build && npx playwright test

demo: ## Build the public demo into frontend/build-demo/ (needs Tesseract and the Playwright browser)
	cd demo && npm ci && npm test && uv run --project ../backend --group demo pytest -q -c ../backend/pyproject.toml --rootdir . --no-cov
	cd demo && npm run render -- out
	cd frontend && npm run build:demo
	cd demo && uv run --project ../backend --group demo \
		python build_index.py out ../frontend/build-demo/folianto/demo/demo-data

test-demo: ## Run the browser test of the built demo
	cd frontend && npx playwright test -c playwright.demo.config.ts

coverage: ## Run all tests with coverage reports (backend/htmlcov, frontend/coverage)
	cd backend && uv run pytest --cov-fail-under=90
	cd frontend && npm run coverage

lint: lint-backend lint-frontend ## Run all linters and type checks

lint-backend:
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy src tests

lint-frontend:
	cd frontend && npm run lint && npm run check

lint-demo: ## Check the Python code of the demo
	cd backend && uv run --group demo ruff check --config pyproject.toml ../demo
	cd backend && uv run --group demo ruff format --config pyproject.toml --check ../demo
	cd backend && uv run --group demo mypy ../demo/build_index.py ../demo/test_build_index.py

lint-shell: ## Check the shell scripts (needs shellcheck)
	shellcheck deploy/*.sh deploy/test/*.sh packaging/*.sh packaging/scripts/*.sh \
		packaging/test/*.sh packaging/files/folianto frontend/e2e/*.sh

format: ## Format all code
	cd backend && uv run ruff format . && uv run ruff check --fix .
	cd frontend && npm run format

api-types: ## Regenerate frontend TypeScript types from the backend OpenAPI schema
	cd backend && uv run folianto openapi > ../frontend/openapi.json
	cd frontend && npm run api:types

build: ## Build the frontend and the backend wheel
	cd frontend && npm run build
	cd backend && uv build

image: ## Build the container image
	docker build -f deploy/Dockerfile -t folianto:dev .

test-image: image ## Build the image, start the Docker Compose stack with it and check both
	deploy/test/smoke.sh

packages: ## Build deb, rpm and Arch Linux packages into dist/
	packaging/build.sh

test-packages: ## Install and test the packages in distribution containers
	packaging/test/run.sh

up: ## Start the Docker Compose stack (creates deploy/.env on first run)
	test -f deploy/.env || cp deploy/.env.example deploy/.env
	$(COMPOSE) up --build -d

down: ## Stop the Docker Compose stack
	$(COMPOSE) down
