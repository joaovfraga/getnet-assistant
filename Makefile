.PHONY: up down ingest test lint format eval eval-score eval-publish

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

# Spec 004: live evaluation (never part of `make test`). Options: CASE, CATEGORY, TRIALS.
eval:
	uv run python -m evals run $(if $(CASE),$(foreach c,$(CASE),--case $(c))) \
		$(if $(CATEGORY),$(foreach c,$(CATEGORY),--category $(c))) \
		$(if $(TRIALS),--trials $(TRIALS))

eval-score:
	uv run python -m evals score $(RUN)

eval-publish:
	uv run python -m evals publish $(RUN) --as $(AS)
