.PHONY: setup doctor prod prod-logs backup dev dev-local down install test test-fast test-real compare check lint fmt typecheck migrate cov clean

UV ?= uv
RUN = $(UV) run

## Lim inn API-nøkler og lag .env (genererer SECRET_KEY og databasepassord)
setup:
	@python3 scripts/setup.py

## Test at nøklene i .env virker (gratis kall)
doctor:
	@python3 scripts/setup.py --check

## Produksjon med HTTPS (Caddy). Krever DOMAIN i .env og DNS som peker hit
prod:
	docker compose -f docker-compose.prod.yml up -d --build

prod-logs:
	docker compose -f docker-compose.prod.yml logs -f --tail=100

## Sikkerhetskopi av databasen til ./backups
backup:
	@mkdir -p backups
	docker compose -f docker-compose.prod.yml exec -T db pg_dump -U klipp klipp | gzip > backups/klipp-$$(date +%Y%m%d-%H%M%S).sql.gz
	@ls -lh backups | tail -3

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

## Kjør i tillegg tester mot ekte whisper og LLM-leverandører (hoppes over uten API-nøkkel)
test-real:
	$(RUN) pytest --run-real-models -m real_models -v

## Blind modelltest på ferdige jobber: make compare BACKENDS="anthropic openai gemini"
BACKENDS ?= anthropic openai gemini
TRANSCRIPTS ?= $(wildcard data/storage/jobs/*/transcript.json)
compare:
	$(RUN) python -m core.llm.compare $(TRANSCRIPTS) --backends $(BACKENDS) --out compare-report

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
