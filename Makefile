# Requires uv (Python 3.14) and Node 26. See README.md.
.PHONY: setup dev api ui test lint seed snapshot examples evals

setup:            ## install deps and load the committed data snapshot
	uv sync --all-extras
	npm --prefix frontend install
	@test -f .env || (cp .env.example .env && echo "Created .env, add your model API key")
	uv run python -m backend.data.load_snapshot

dev:              ## run API (:8000) and UI (:5173) together; Ctrl-C stops both and frees the ports
	@./scripts/dev.sh

api:
	uv run uvicorn backend.api.main:app --reload --port 8000

ui:
	npm --prefix frontend run dev

test:             ## unit tests (no network, no model calls)
	uv run pytest

lint:
	uv run ruff check backend tests evals

seed:             ## rebuild the database from public downloads (slow, needs network)
	uv run python -m backend.data.seed

snapshot:         ## write the committed snapshot from the current database
	uv run python -m backend.data.snapshot

examples:         ## re-record the example chats in examples/ (scripted model, real tools; no key)
	uv run python -m backend.data.examples record

evals:            ## golden questions against the real model (costs tokens)
	uv run python -m evals.run
