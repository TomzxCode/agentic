.PHONY: help install dev-backend dev-worker dev-frontend dev-tray test test-frontend test-backend coverage-backend coverage-frontend lint lint-frontend typecheck build docs docs-serve run run-dev

# Extra pytest args for the test target, e.g.
#   make test-backend COV="--cov=agentic --cov=agentic_cli --cov-report=term-missing"
COV ?=

# Extra args for run/run-dev, e.g.
#   make run-dev ARGS="--api-port 9000 --frontend-port 5300"
ARGS ?=

help:
	@echo "install             install backend + CLI (workspace) and frontend deps"
	@echo "dev-backend         run the API with reload on 0.0.0.0:8600"
	@echo "dev-worker          run the agent-run worker"
	@echo "dev-frontend        run the Vite dev server on 0.0.0.0:5173"
	@echo "dev-tray            run the menu-bar/tray companion (global hotkey + Mark Done)"
	@echo "test                run backend + CLI and frontend tests (fast, no coverage)"
	@echo "test-backend        run backend + CLI tests (parallel, no coverage)"
	@echo "test-frontend       run frontend (Vitest) tests (no coverage)"
	@echo "coverage-backend    backend + CLI tests, write coverage.xml (parallel)"
	@echo "coverage-frontend   frontend tests, write frontend/coverage/"
	@echo "lint                ruff format + check"
	@echo "lint-frontend       eslint + prettier check (frontend)"
	@echo "typecheck           ty check (static type checking)"
	@echo "build               build the SPA into backend/static"
	@echo "docs                build the documentation site into site/"
	@echo "docs-serve          serve the documentation site with live reload"
	@echo "docs-demo           seed the screenshots' demo database (scripts/docs_demo.py)"
	@echo "docs-shots          capture the docs screenshots from the running demo server"
	@echo "run                 serve API + worker + frontend dev server + tray (free ports from :8600 and :5173)"
	@echo "run-dev             like run, with the API reloading on file changes (ARGS=\"...\" to pin ports)"

install:
	uv sync
	cd frontend && pnpm install

dev-backend:
	uv run agentic-server serve --host 0.0.0.0 --port 8600 --reload

dev-worker:
	uv run agentic-server worker

dev-frontend:
	cd frontend && pnpm run dev

dev-tray:
	AGENTIC_STACK_URL=http://localhost:5173/stack uv run agentic-stack

test: test-backend test-frontend

test-backend:
	uv run pytest -q -n auto $(COV)

test-frontend:
	cd frontend && pnpm run test

coverage-backend:
	uv run pytest -q -n auto --cov=agentic --cov=agentic_cli --cov-report=term-missing --cov-report=xml:coverage.xml

coverage-frontend:
	cd frontend && pnpm run coverage

lint:
	uv run ruff format . && uv run ruff check --fix .

lint-frontend:
	cd frontend && pnpm run lint && pnpm run format:check

typecheck:
	uv run ty check

build:
	cd frontend && pnpm run build

docs:
	uv run zensical build --clean

docs-serve:
	uv run zensical serve --dev-addr 0.0.0.0:8000

docs-demo:
	uv run --no-sync python scripts/docs_demo.py

docs-shots:
	node scripts/docs_screenshots.mjs

run:
	@uv run python scripts/dev.py $(ARGS)

# Like run, with the API reloading when backend files change.
run-dev:
	@uv run python scripts/dev.py --reload $(ARGS)
