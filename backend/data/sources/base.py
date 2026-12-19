"""Shared pieces for dataset modules. Each module exposes SOURCE, fetch(raw_dir) and load(conn, path)."""

import datetime as dt
from dataclasses import dataclass
from pathlib import Path

import httpx
from sqlalchemy import Connection, text

UA = {"User-Agent": "airport-investment-agent/0.1 (educational project)"}


@dataclass(frozen=True)
class SourceInfo:
    id: str
    publisher: str
    dataset: str
    url: str
    as_of: str
    notes: str = ""


def download(url: str, dest: Path, timeout: float = 600) -> Path:
    """Download once; an existing file is reused so reseeding is cheap."""
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with httpx.stream("GET", url, headers=UA, follow_redirects=True, timeout=timeout) as r:
        r.raise_for_status()
        with tmp.open("wb") as f:
            for chunk in r.iter_bytes():
                f.write(chunk)
    tmp.rename(dest)
    return dest


def record_source(conn: Connection, s: SourceInfo, retrieved: str | None = None) -> None:
    conn.execute(
        text(
            "INSERT OR REPLACE INTO sources (id, publisher, dataset, url, as_of, retrieved, notes) "
            "VALUES (:id, :publisher, :dataset, :url, :as_of, :retrieved, :notes)"
        ),
        {**s.__dict__, "retrieved": retrieved or dt.date.today().isoformat()},
    )
