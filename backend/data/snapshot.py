"""Write the data tables to compressed CSVs in backend/data/snapshot/ so a clone works offline."""

from pathlib import Path

import pandas as pd

from backend.data.db import connect

SNAPSHOT = Path(__file__).with_name("snapshot")
TABLES = ["sources", "airports", "enplanements", "route_segments", "ontime", "aip_grants", "connecting",
          "rag_docs", "rag_chunks"]


def main() -> None:
    SNAPSHOT.mkdir(exist_ok=True)
    with connect() as conn:
        for t in TABLES:
            df = pd.read_sql_table(t, conn)
            df.to_csv(SNAPSHOT / f"{t}.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
            print(f"{t}: {len(df)} rows")


if __name__ == "__main__":
    main()
