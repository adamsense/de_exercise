"""Build the local SQLite database from the committed snapshot: run by `make setup`, no network."""

import sys

import pandas as pd
from sqlalchemy import text

from backend.config import get_settings
from backend.data.db import connect, create_schema
from backend.data.snapshot import SNAPSHOT, TABLES


def main(force: bool = False) -> None:
    db = get_settings().db_path
    if db.exists() and not force:
        print(f"Database exists at {db}; use --force to reload the snapshot.")
        return
    db.parent.mkdir(parents=True, exist_ok=True)
    with connect() as conn:
        create_schema(conn)
        for t in TABLES:
            df = pd.read_csv(SNAPSHOT / f"{t}.csv.gz", keep_default_na=False, na_values=[""])
            conn.execute(text(f"DELETE FROM {t}"))
            df.to_sql(t, conn, if_exists="append", index=False)
            print(f"{t}: {len(df)} rows")
        from backend.rag.index import (
            build_vectors,  # embeds locally; downloads the small model once
        )
        print(f"rag_vec: {build_vectors(conn)} passages embedded")
    from backend.data.examples import load as load_examples
    print(f"examples: {load_examples()} chat sessions")


if __name__ == "__main__":
    main(force="--force" in sys.argv)
