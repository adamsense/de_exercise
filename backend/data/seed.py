"""Rebuild the database from public downloads: `make seed`. Then `make snapshot` to commit the result.

One source only: `python -m backend.data.seed --only bts_t100`.
"""

import argparse
import time
from pathlib import Path

from backend.data.db import connect, create_schema
from backend.data.sources import SOURCES

RAW = Path(__file__).with_name("raw")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", help="source ids to refresh; default all")
    only = ap.parse_args().only
    with connect() as conn:
        create_schema(conn)
    for mod in SOURCES:
        if only and mod.SOURCE.id not in only:
            continue
        t = time.time()
        print(f"{mod.SOURCE.id}: downloading…", flush=True)
        path = mod.fetch(RAW)
        with connect() as conn:  # one transaction per source: a failure keeps earlier sources
            n = mod.load(conn, path)
        print(f"{mod.SOURCE.id}: {n} rows ({time.time() - t:.0f}s)")


if __name__ == "__main__":
    main()
