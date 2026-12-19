"""FAA commercial service enplanements (CY2019-CY2025) and hub category. Each file holds two years."""

from pathlib import Path

import pandas as pd
from sqlalchemy import Connection, text

from .base import SourceInfo, download, record_source

PAGE = "https://www.faa.gov/airports/planning_capacity/passenger_allcargo_stats/passenger"
FILES = {  # file year -> URL; each file has that year and the year before
    2020: "https://www.faa.gov/sites/faa.gov/files/airports/planning_capacity/passenger_allcargo_stats/passenger/cy20-commercial-service-enplanements.xlsx",
    2022: "https://www.faa.gov/sites/faa.gov/files/2023-09/cy22-commercial-service-enplanements.xlsx",
    2024: f"{PAGE}/arp-cy2024-commercial-service-enplanements.xlsx",
    2025: f"{PAGE}/arp-cy2025-commercial-service-enplanements.xlsx",
}
SOURCE = SourceInfo(
    id="faa_enplanements",
    publisher="FAA",
    dataset="Commercial Service Airports, enplanements (ACAIS)",
    url=PAGE,
    as_of="CY2019-CY2025 (CY2025 final, Sep 2026)",
    notes="Hub category (L/M/S/N) from the CY2025 file. Enplanements = boarding passengers.",
)


def fetch(raw_dir: Path) -> Path:
    for year, url in FILES.items():
        download(url, raw_dir / f"faa_cs_cy{year}.xlsx")
    return raw_dir


def _read(path: Path) -> pd.DataFrame:
    df = pd.read_excel(path, header=0)
    df.columns = [str(c).strip() for c in df.columns]
    return df[df["Locid"].notna()]


def load(conn: Connection, raw_dir: Path) -> int:
    rows: dict[tuple[str, int], dict] = {}
    for file_year in sorted(FILES):
        df = _read(raw_dir / f"faa_cs_cy{file_year}.xlsx")
        for y in (file_year - 1, file_year):
            col = f"CY {y % 100:02d} Enplanements"
            for lid, hub, n in zip(df["Locid"], df["Hub"], df[col]):
                if pd.notna(n):
                    # later files win: they carry the FAA's revised figures
                    rows[(str(lid).strip().upper(), y)] = {
                        "faa_lid": str(lid).strip().upper(),
                        "year": y,
                        "enplanements": int(n),
                        "hub": None if pd.isna(hub) else str(hub).strip(),
                    }
    conn.execute(text("DELETE FROM enplanements"))
    pd.DataFrame(rows.values()).to_sql("enplanements", conn, if_exists="append", index=False)
    record_source(conn, SOURCE)
    return len(rows)
