"""FAA Airport Improvement Program grants, FY2022-FY2026, summed per airport and fiscal year."""

import re
from pathlib import Path

import pandas as pd
from sqlalchemy import Connection, text

from .base import SourceInfo, download, record_source

BASE = "https://www.faa.gov/sites/faa.gov/files"
FILES = {
    2022: f"{BASE}/2022-12/FY2022-AIP-grants.xlsx",
    2023: f"{BASE}/2023-10/FY2023-AIP-grants.xlsx",
    2024: f"{BASE}/2024-10/FY2024-AIP-grants.xlsx",
    2025: f"{BASE}/2025-11/FY_2025_AIP_Grants.xlsx",
    2026: f"{BASE}/2026-11/FY2026-AIP-grants.xlsx",
}
SOURCE = SourceInfo(
    id="faa_aip_grants",
    publisher="FAA",
    dataset="AIP Grant Histories (all grants)",
    url="https://www.faa.gov/airports/aip/grant_histories",
    as_of="FY2022-FY2026",
    notes="Total amount includes entitlement, discretionary and supplemental funds.",
)


def fetch(raw_dir: Path) -> Path:
    for fy, url in FILES.items():
        download(url, raw_dir / f"faa_aip_fy{fy}.xlsx")
    return raw_dir


def _read(path: Path) -> pd.DataFrame:
    raw = pd.read_excel(path, header=None)
    hdr = next(i for i in range(10) if "LocID" in raw.iloc[i].astype(str).tolist())
    df = raw.iloc[hdr + 1 :].copy()
    df.columns = [re.sub(r"\s+", " ", str(c)).strip() for c in raw.iloc[hdr]]
    return df[df["LocID"].notna()]


def load(conn: Connection, raw_dir: Path) -> int:
    frames = []
    for fy in FILES:
        df = _read(raw_dir / f"faa_aip_fy{fy}.xlsx")
        df = pd.DataFrame(
            {
                "faa_lid": df["LocID"].astype(str).str.strip().str.upper(),
                "total": pd.to_numeric(df["Total Amount"], errors="coerce").fillna(0),
            }
        )
        g = df.groupby("faa_lid").agg(total_usd=("total", "sum"), n_grants=("total", "size"))
        g["fiscal_year"] = fy
        frames.append(g.reset_index())
    out = pd.concat(frames)
    out["total_usd"] = out.total_usd.round().astype(int)
    conn.execute(text("DELETE FROM aip_grants"))
    out.to_sql("aip_grants", conn, if_exists="append", index=False)
    record_source(conn, SOURCE)
    return len(out)
