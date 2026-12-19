"""BTS on-time reporting: share of departures 15+ minutes late, per origin airport, one year."""

import zipfile
from pathlib import Path

import pandas as pd
from sqlalchemy import Connection, text

from .base import SourceInfo, download, record_source

YEAR = 2025
URL = "https://transtats.bts.gov/PREZIP/On_Time_Reporting_Carrier_On_Time_Performance_1987_present_{y}_{m}.zip"
SOURCE = SourceInfo(
    id="bts_ontime",
    publisher="BTS",
    dataset="Reporting Carrier On-Time Performance",
    url="https://www.transtats.bts.gov/Fields.asp?gnoyr_VQ=FGJ",
    as_of=f"{YEAR} (Jan-Dec)",
    notes="Domestic flights of the largest US carriers only (reporting carriers). "
    "Delayed = departure 15+ minutes late.",
)


def fetch(raw_dir: Path, year: int = YEAR) -> Path:
    for m in range(1, 13):
        download(URL.format(y=year, m=m), raw_dir / "ontime" / f"ontime_{year}_{m:02d}.zip")
    return raw_dir / "ontime"


def load(conn: Connection, folder: Path) -> int:
    cols = ["Year", "Origin", "DepDel15", "DepDelayMinutes", "Cancelled"]
    parts = []
    for zpath in sorted(folder.glob(f"ontime_{YEAR}_*.zip")):
        with zipfile.ZipFile(zpath) as z:
            name = next(n for n in z.namelist() if n.endswith(".csv"))
            with z.open(name) as f:
                parts.append(pd.read_csv(f, usecols=cols))
    df = pd.concat(parts)
    flown = df[df.Cancelled == 0]
    g = flown.groupby(["Origin", "Year"]).agg(
        flights=("DepDel15", "size"), delayed_share=("DepDel15", "mean"),
        avg_dep_delay_min=("DepDelayMinutes", "mean"))
    g["cancelled_share"] = df.groupby(["Origin", "Year"]).Cancelled.mean()
    g = g.reset_index().rename(columns={"Origin": "iata", "Year": "year"}).round(4)
    conn.execute(text("DELETE FROM ontime"))
    g.to_sql("ontime", conn, if_exists="append", index=False)
    record_source(conn, SOURCE)
    return len(g)
