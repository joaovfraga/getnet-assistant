.PHONY: up down ingest test lint format

up:
	docker compose up --build

down:
	docker compose down

ingest:
	docker compose run --rm ingest

test:
	uv run pytest

lint:
	uv run ruff check . && uv run ruff format --check .

format:
	uv run ruff check --fix . && uv run ruff format .
