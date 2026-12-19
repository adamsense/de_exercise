"""OurAirports: names, cities, coordinates and codes for US airports with an IATA code."""

from pathlib import Path

import pandas as pd
from sqlalchemy import Connection, text

from .base import SourceInfo, download, record_source

URL = "https://davidmegginson.github.io/ourairports-data/airports.csv"
SOURCE = SourceInfo(
    id="ourairports",
    publisher="OurAirports (public domain)",
    dataset="airports.csv",
    url=URL,
    as_of="2026-12",
    notes="Used for names, coordinates and the IATA to FAA code mapping.",
)


def fetch(raw_dir: Path) -> Path:
    return download(URL, raw_dir / "ourairports_airports.csv")


def load(conn: Connection, path: Path) -> int:
    df = pd.read_csv(path, keep_default_na=False, dtype=str)
    df = df[(df.iso_country == "US") & (df.iata_code.str.len() == 3)]
    df = df[df.type.isin(["large_airport", "medium_airport", "small_airport"])]
    out = pd.DataFrame(
        {
            "iata": df.iata_code.str.upper(),
            "faa_lid": df.local_code.where(df.local_code != "", df.iata_code).str.upper(),
            "name": df.name,
            "city": df.municipality,
            "state": df.iso_region.str.removeprefix("US-"),
            "lat": df.latitude_deg.astype(float),
            "lon": df.longitude_deg.astype(float),
            "airport_type": df.type,
        }
    ).drop_duplicates("iata")
    conn.execute(text("DELETE FROM airports"))
    out.to_sql("airports", conn, if_exists="append", index=False)
    record_source(conn, SOURCE)
    return len(out)
