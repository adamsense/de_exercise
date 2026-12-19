"""BTS T-100 Segment (all carriers): seats, passengers and distance per route, scheduled passenger service.

TranStats has no file URL for T-100, so fetch() submits its download form, the same way a browser does.
"""

import io
import re
import zipfile
from pathlib import Path

import httpx
import pandas as pd
from sqlalchemy import Connection, text

from .base import SourceInfo, record_source

YEARS = (2019, 2025)  # base and latest year: growth in seats and passengers
FORM = "https://www.transtats.bts.gov/DL_SelectFields.aspx?gnoyr_VQ=FMG&QO_fu146_anzr=Nv4%20Pn44vr45"
FIELDS = ["DEPARTURES_PERFORMED", "SEATS", "PASSENGERS", "DISTANCE", "UNIQUE_CARRIER",
          "UNIQUE_CARRIER_NAME", "ORIGIN", "ORIGIN_COUNTRY", "DEST", "DEST_COUNTRY", "YEAR", "CLASS"]
SOURCE = SourceInfo(
    id="bts_t100",
    publisher="BTS",
    dataset="T-100 Segment (All Carriers)",
    url="https://www.transtats.bts.gov/Fields.asp?gnoyr_VQ=FMG",
    as_of="2019 and 2025 (Jan-Dec each)",
    notes="Class F (scheduled passenger service) only; cargo-only flights excluded. "
    "Departures from US airports, US and foreign carriers.",
)


def fetch(raw_dir: Path) -> list[Path]:
    return [_fetch_year(raw_dir, y) for y in YEARS]


def _fetch_year(raw_dir: Path, year: int) -> Path:
    dest = raw_dir / f"t100_segment_{year}.csv"
    if dest.exists():
        return dest
    with httpx.Client(headers={"User-Agent": "Mozilla/5.0"}, follow_redirects=True, timeout=600) as c:
        page = c.get(FORM).text
        hidden = dict(re.findall(r'<input type="hidden" name="([^"]+)" id="[^"]*" value="([^"]*)"', page))
        form = {**hidden, "cboGeography": "All", "cboYear": str(year), "cboPeriod": "All",
                "chkDownloadZip": "on", "btnDownload": "Download", **{f: "on" for f in FIELDS}}
        r = c.post(FORM, data=form)
        r.raise_for_status()
        if r.content[:2] != b"PK":
            raise RuntimeError("TranStats did not return a zip; the form may have changed")
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        name = next(n for n in z.namelist() if n.startswith("T_T100"))
        raw_dir.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(z.read(name))
    return dest


def load(conn: Connection, paths: list[Path]) -> int:
    df = pd.concat([pd.read_csv(p, low_memory=False) for p in paths], ignore_index=True)
    df = df[(df.CLASS == "F") & (df.ORIGIN_COUNTRY == "US") & (df.SEATS > 0)]
    g = (
        df.groupby(["YEAR", "ORIGIN", "DEST", "DEST_COUNTRY", "UNIQUE_CARRIER"], as_index=False)
        .agg(carrier_name=("UNIQUE_CARRIER_NAME", "first"), departures=("DEPARTURES_PERFORMED", "sum"),
             seats=("SEATS", "sum"), passengers=("PASSENGERS", "sum"), distance_mi=("DISTANCE", "max"))
        .rename(columns={"YEAR": "year", "ORIGIN": "origin", "DEST": "dest",
                         "DEST_COUNTRY": "dest_country", "UNIQUE_CARRIER": "carrier"})
    )
    for c in ("departures", "seats", "passengers", "distance_mi"):
        g[c] = g[c].round().astype(int)
    conn.execute(text("DELETE FROM route_segments"))
    g.to_sql("route_segments", conn, if_exists="append", index=False)
    record_source(conn, SOURCE)
    return len(g)
