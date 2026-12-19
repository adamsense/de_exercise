"""BTS DB1B Market (10% ticket sample): share of boarding passengers who are connecting, per airport.

Shown in tables for context, not scored. One quarter keeps the download to about 110 MB.
"""

import zipfile
from pathlib import Path

import pandas as pd
from sqlalchemy import Connection, text

from .base import SourceInfo, download, record_source

YEAR, QUARTER = 2025, 2
URL = f"https://transtats.bts.gov/PREZIP/Origin_and_Destination_Survey_DB1BMarket_{YEAR}_{QUARTER}.zip"
SOURCE = SourceInfo(
    id="bts_db1b",
    publisher="BTS",
    dataset="Airline Origin and Destination Survey (DB1B Market)",
    url="https://www.transtats.bts.gov/Fields.asp?gnoyr_VQ=FHK",
    as_of=f"{YEAR} Q{QUARTER}",
    notes="10% sample of domestic tickets. Connecting share = connecting boardings / all boardings.",
)


def fetch(raw_dir: Path) -> Path:
    return download(URL, raw_dir / f"db1b_market_{YEAR}_q{QUARTER}.zip", timeout=1800)


def load(conn: Connection, path: Path) -> int:
    with zipfile.ZipFile(path) as z:
        name = next(n for n in z.namelist() if n.endswith(".csv"))
        with z.open(name) as f:
            df = pd.read_csv(f, usecols=["Origin", "AirportGroup", "Passengers"])
    origin = df.groupby("Origin").Passengers.sum()
    # "BOS:ORD:SFO" means the passenger boarded again at ORD: a connection.
    mids = df.AirportGroup.str.split(":").str[1:-1]
    conn_rows = df.assign(mid=mids).explode("mid").dropna(subset=["mid"])
    connecting = conn_rows.groupby("mid").Passengers.sum()
    total = origin.add(connecting, fill_value=0)
    out = pd.DataFrame({
        "iata": total.index,
        "period": f"{YEAR}-Q{QUARTER}",
        "connecting_share": (connecting.reindex(total.index).fillna(0) / total).round(4),
        "sample_passengers": total.astype(int),
    })
    out = out[out.sample_passengers >= 500]  # tiny samples are noise
    conn.execute(text("DELETE FROM connecting"))
    out.to_sql("connecting", conn, if_exists="append", index=False)
    record_source(conn, SOURCE)
    return len(out)
