PYTHON ?= python
VENV := backend/.venv

ifeq ($(OS),Windows_NT)
VENV_BIN := $(VENV)/Scripts
else
VENV_BIN := $(VENV)/bin
endif

PY := $(abspath $(VENV_BIN))/python
CONCURRENCY ?= 5
EVAL_ARGS ?=

.PHONY: setup migrate seed dev dev-api dev-web lint typecheck test build eval check

setup:
	$(PYTHON) -m venv $(VENV)
	$(PY) -m pip install --upgrade pip
	$(PY) -m pip install -r backend/requirements-dev.txt
	cd frontend && npm ci

migrate:
	cd backend && $(PY) -m alembic upgrade head

seed:
	cd backend && $(PY) -m app.seed

dev-api:
	cd backend && $(PY) -m uvicorn --factory app.main:build_app --reload --port 8000

dev-web:
	cd frontend && npm run dev

dev:
	$(MAKE) -j2 dev-api dev-web

lint:
	cd backend && $(PY) -m ruff check . && $(PY) -m ruff format --check .
	cd evals && $(PY) -m ruff check . && $(PY) -m ruff format --check .
	cd frontend && npm run lint

typecheck:
	cd backend && $(PY) -m mypy app tests
	cd evals && $(PY) -m mypy run_evals.py twiggy_evals tests
	cd frontend && npx tsc -b --noEmit

test:
	cd backend && $(PY) -m pytest -q
	cd evals && $(PY) -m pytest -q
	cd frontend && npm test

build:
	cd frontend && npm run build

eval:
	cd evals && $(PY) run_evals.py --concurrency $(CONCURRENCY) $(EVAL_ARGS)

check: lint typecheck test build
