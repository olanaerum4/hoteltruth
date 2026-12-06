.PHONY: dev dev-local down install test test-fast test-real check lint fmt typecheck migrate cov clean

UV ?= uv
RUN = $(UV) run

## Start hele stacken (Postgres, Redis, migrering, API, worker, beat) i Docker
dev:
	@test -f .env || cp .env.example .env
	docker compose up --build

down:
	docker compose down

## Kjør uten Docker: SQLite + lokal Redis, worker i bakgrunnen
dev-local: install
	@mkdir -p data
	DATABASE_URL=sqlite:///./data/klipp.db STORAGE_ROOT=./data/storage $(RUN) alembic upgrade head
	@echo "Starter worker og API på http://localhost:8000"
	DATABASE_URL=sqlite:///./data/klipp.db STORAGE_ROOT=./data/storage $(RUN) celery -A worker.celery_app worker --loglevel=INFO --concurrency=2 & \
	DATABASE_URL=sqlite:///./data/klipp.db STORAGE_ROOT=./data/storage $(RUN) uvicorn api.main:create_app --factory --reload --port 8000

install:
	$(UV) sync --extra whisper

migrate:
	$(RUN) alembic upgrade head

## Alle tester (LLM og whisper mockes) med dekningskrav på core/
test:
	$(RUN) pytest --cov=core --cov-report=term --cov-fail-under=80

test-fast:
	$(RUN) pytest -m "not integration and not e2e" -q

## Kjør i tillegg tester mot ekte whisper og Anthropic (krever modell og API-nøkkel)
test-real:
	$(RUN) pytest --run-real-models -m real_models -v

## Lint + formatsjekk + typesjekk (brukes i CI)
check: lint typecheck

lint:
	$(RUN) ruff check .
	$(RUN) ruff format --check .

fmt:
	$(RUN) ruff format .
	$(RUN) ruff check --fix .

typecheck:
	$(RUN) mypy .

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache .coverage htmlcov
