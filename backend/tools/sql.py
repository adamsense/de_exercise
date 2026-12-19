"""Guarded read-only SQL: a fallback for questions the typed tools don't cover."""

import re
import sqlite3

from pydantic import BaseModel, Field

from backend.config import get_settings

from .base import ToolResult

TABLES = ("airports, enplanements(faa_lid, year, enplanements, hub), route_segments(year, origin, dest, "
          "dest_country, carrier, carrier_name, departures, seats, passengers, distance_mi), "
          "ontime(iata, year, flights, delayed_share, avg_dep_delay_min, cancelled_share), "
          "aip_grants(faa_lid, fiscal_year, total_usd, n_grants), connecting(iata, period, "
          "connecting_share, sample_passengers), sources")
FORBIDDEN = re.compile(r"\b(insert|update|delete|drop|alter|create|attach|detach|pragma|replace|vacuum)\b", re.IGNORECASE)
MAX_ROWS = 200


class SqlArgs(BaseModel):
    sql: str = Field(description=f"One SELECT statement over: {TABLES}. Join airports.faa_lid to "
                     "enplanements/aip_grants; other tables use IATA codes.")


def run_sql(sql: str) -> ToolResult:
    """Read-only SQL fallback for questions no other tool answers. One SELECT; at most 200 rows.
    Prefer the typed tools: they attach sources and assumptions for you."""
    s = sql.strip().rstrip(";")
    if ";" in s or not re.match(r"^\s*(select|with)\b", s, re.IGNORECASE) or FORBIDDEN.search(s):
        return ToolResult.fail("only a single SELECT statement is allowed")
    db = get_settings().db_path
    # A read-only connection is the real guard; the checks above give a clearer error.
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=5)
    con.set_progress_handler(lambda: 1 if _budget.tick() else 0, 10_000)
    _budget.reset()
    try:
        cur = con.execute(s)
        cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchmany(MAX_ROWS + 1)]
    except sqlite3.Error as e:
        return ToolResult.fail(f"SQL error: {e}. Check table and column names and try again.")
    finally:
        con.close()
    cut = len(rows) > MAX_ROWS
    return ToolResult(summary=f"{min(len(rows), MAX_ROWS)} rows" + (" (cut at 200)" if cut else ""),
                      data={"columns": cols, "rows": rows[:MAX_ROWS], "sql": s},
                      assumptions=["Custom query: check which tables it read for source and date."])


class _Budget:
    """Stops runaway queries after about 20M SQLite VM steps."""

    def __init__(self, limit: int = 2000):
        self.limit, self.n = limit, 0

    def reset(self):
        self.n = 0

    def tick(self) -> bool:
        self.n += 1
        return self.n > self.limit


_budget = _Budget()
