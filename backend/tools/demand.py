"""Demand gap signals for an airport. The arithmetic lives in backend.scoring.demand."""

from pydantic import BaseModel, Field

from backend.data.db import connect, query
from backend.data.metrics import BASE, LATEST
from backend.scoring.demand import demand_gap

from .base import ToolResult, save_result_set, sources

SQL = f"""
WITH s AS (
  SELECT origin,
         SUM(CASE WHEN year = {LATEST} THEN seats END) AS seats_latest,
         SUM(CASE WHEN year = {BASE} THEN seats END) AS seats_base,
         SUM(CASE WHEN year = {LATEST} THEN passengers END) AS pax_latest,
         SUM(CASE WHEN year = {BASE} THEN passengers END) AS pax_base
  FROM route_segments GROUP BY origin
)
SELECT a.iata, a.name, s.*, o.delayed_share
FROM airports a
JOIN enplanements e ON e.faa_lid = a.faa_lid AND e.year = {LATEST} AND e.hub IN ('L','M','S','N')
JOIN s ON s.origin = a.iata
LEFT JOIN ontime o ON o.iata = a.iata AND o.year = {LATEST}
"""


class DemandArgs(BaseModel):
    code: str = Field(description="IATA code of the airport")


def demand_gap_signals(code: str) -> ToolResult:
    """Proxies for unmet demand at one airport: load factor, share of delayed departures, and
    passenger growth against seat growth since 2019, each with its percentile among US commercial
    airports. Use for 'unmet demand' or 'capacity constrained' questions. The why is not here:
    use search_documents for that."""
    code = code.upper()
    with connect() as conn:
        universe = query(conn, SQL)
        srcs = sources(conn, ["bts_t100", "bts_ontime"])
    found = demand_gap(universe, [code])
    if not found:
        return ToolResult.fail(f"no scheduled passenger data for {code}")
    d = found[0]
    name = next(r["name"] for r in universe if r["iata"] == code)
    data = {"airport": code, "name": name, "base_year": BASE, "year": LATEST, **d}
    rs = save_result_set("demand_gap", f"{code} demand gap signals", {"code": code}, data, srcs)
    s, p = d["signals"], d["percentiles"]
    parts = [f"load factor {s['load_factor']:.0%} (pct {p['load_factor']})" if s["load_factor"] else None,
             f"delayed {s['delayed_share']:.0%} (pct {p['delayed_share']})" if s["delayed_share"] else None,
             f"passengers {s['pax_growth']:+.1%} vs seats {s['seat_growth']:+.1%} since {BASE}"
             if s["pax_growth"] is not None and s["seat_growth"] is not None else None]
    return ToolResult(
        summary=f"{code}: {d['verdict']} demand gap signals; " + "; ".join(x for x in parts if x),
        data=data, sources=srcs, result_set_id=rs,
        assumptions=["Unmet demand is estimated from proxies, not measured: no public data counts "
                     "travellers who could not fly.",
                     "A signal at or above the 75th percentile of US commercial airports counts as "
                     "pointing to unmet demand.",
                     f"Growth compares {LATEST} with {BASE}, BTS T-100 scheduled passenger flights.",
                     "Delays cover domestic flights of the largest US carriers only."])
