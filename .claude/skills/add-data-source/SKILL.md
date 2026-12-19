---
name: add-data-source
description: Ingest a new public dataset into the SQLite database with source metadata and snapshot support. Use when adding or replacing a dataset (a new table from a download or API). Not for writing queries over existing tables, not for changing scoring, and not for live API calls at question time (use add-agent-tool).
---

# Add a data source

A dataset is only usable by the agent if every row can be traced to a publisher and a date.

## Steps
1. Add the table to `backend/data/schema.sql` (`CREATE TABLE IF NOT EXISTS`). Put the unit in
   column names (`distance_mi`, `total_usd`).
2. Create `backend/data/sources/<name>.py`, following `ourairports.py`:
   - `SOURCE`: a `SourceInfo` with publisher, dataset, URL and the true `as_of` period.
   - `fetch(raw_dir)`: download into `backend/data/raw/` with `download()`, which skips existing files.
   - `load(conn, path) -> int`: replace the table's rows, keep US commercial airports only,
     upper-case codes, then `record_source(conn, SOURCE)`.
3. Add the module to `SOURCES` in `backend/data/sources/__init__.py`, and the table to `TABLES`
   in `backend/data/snapshot.py` so a clone works offline.
4. Add a test to `tests/test_data_sources.py` that loads a tiny inline fixture through `load()`.
5. Run `uv run pytest tests/test_data_sources.py`, then
   `uv run python -m backend.data.seed --only <id>` and `make snapshot`.

## Done when
- The new test passes and `sources` lists the dataset with its `as_of`.
- `uv run python -m backend.data.load_snapshot --force` rebuilds the table from the snapshot.

## Watch for
- Partial years and silent unit changes. Record the real coverage in `as_of`, e.g. `2025-01..2025-09`.
- Snapshot size. Drop unused columns and aggregate before saving; the snapshot is committed.
