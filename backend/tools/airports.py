"""Airport lookup, ranking and comparison tools. Scores come from backend.scoring, never from the model."""

from pydantic import BaseModel, Field

from backend.data.db import connect, query
from backend.data.metrics import (
    BASE,
    LATEST,
    METRIC_INFO,
    apply_overrides,
    load_universe,
    to_metrics,
)
from backend.data.regions import CITY_ALIASES, REGIONS
from backend.scoring import DEFAULT_WEIGHTS, score_airports
from backend.scoring.model import LONG_HAUL_MILES, PART_LABELS

from .base import SourceRef, ToolResult, current_session, save_result_set, sources

SCORE_SOURCES = ["faa_enplanements", "bts_t100", "bts_ontime", "faa_aip_grants", "ourairports"]
SCORE_ASSUMPTIONS = [
    "The investment score (0-100) is a proxy for renovation profit potential, not profit: "
    "no public dataset reports airport profit.",
    "Each part is a percentile against all US primary commercial airports (FAA hub L/M/S/N), "
    "so a score does not change when the question covers fewer airports.",
    f"Long-haul means a flight over {LONG_HAUL_MILES:,} miles.",
    f"Demand growth compares {LATEST} with {BASE} to skip the pandemic dip; airports with under "
    "10,000 boardings in 2019 get no growth figure.",
    "Delays cover domestic flights of the largest US carriers only (BTS reporting carriers).",
    "Not in the score: construction cost, land, local politics, airport finances.",
]


# ---------- resolve ----------
class ResolveArgs(BaseModel):
    text: str = Field(description="A place as the analyst wrote it: airport code, airport name, "
                      "city, state or region, e.g. 'LA', 'Santa Ana', 'New England', 'Bradley'.")


def resolve_places(text: str) -> ToolResult:
    """Turn a place name into airport codes. Returns the default reading plus alternatives so the
    answer can say how an ambiguous name was read. Use before any tool that takes codes."""
    t = text.strip()
    low = t.lower()
    with connect() as conn:
        for name, states in REGIONS.items():
            if low == name.lower():
                rows = query(conn, "SELECT a.iata, a.name, a.state FROM airports a JOIN enplanements e "
                             "ON e.faa_lid = a.faa_lid AND e.year = :y WHERE e.hub IN ('L','M','S','N') "
                             f"AND a.state IN ({','.join(repr(s) for s in states)}) ORDER BY a.state",
                             y=LATEST)
                return ToolResult(summary=f"{name} = {', '.join(states)}: {len(rows)} commercial airports",
                                  data={"kind": "region", "region": name, "states": states, "airports": rows},
                                  assumptions=[f"{name} read as {', '.join(states)}."])
        if low in CITY_ALIASES:
            codes = CITY_ALIASES[low]
            rows = query(conn, f"SELECT iata, name, state FROM airports WHERE iata IN "
                         f"({','.join(repr(c) for c in codes)})")
            by = {r["iata"]: r for r in rows}
            ordered = [by[c] for c in codes if c in by]
            alt = [c for c in codes[1:]]
            note = f"'{t}' read as {codes[0]}" + (f"; also possible: {', '.join(alt)}." if alt else ".")
            return ToolResult(summary=note, data={"kind": "alias", "default": codes[0], "airports": ordered},
                              assumptions=[note])
        rows = query(conn, "SELECT iata, name, city, state FROM airports WHERE iata = :c "
                     "OR lower(name) LIKE :q OR lower(city) = :l LIMIT 8",
                     c=t.upper(), q=f"%{low}%", l=low)
    if not rows:
        return ToolResult.fail(f"no US airport matches '{t}'")
    return ToolResult(summary=f"'{t}' matches {', '.join(r['iata'] for r in rows)}",
                      data={"kind": "match", "default": rows[0]["iata"], "airports": rows})


# ---------- shared ----------
def _universe(include_overrides: bool):
    with connect() as conn:
        rows = load_universe(conn)
        # An override belongs to the session where the analyst accepted it, never to everyone.
        ov = query(conn, "SELECT iata, metric, value, source_url, publisher, published FROM overrides "
                   "WHERE session_id = :s", s=current_session.get()) if include_overrides else []
        srcs = sources(conn, SCORE_SOURCES)
    used = apply_overrides(rows, ov)
    if used:
        srcs.append(SourceRef(id="analyst_override", publisher="Analyst override", dataset="web value "
                              "accepted by the analyst", as_of="see override", url="", kind="web"))
    return rows, used, srcs


def _codes_for(region: str | None, states: list[str] | None, codes: list[str] | None,
               rows: list[dict]) -> tuple[list[str], str]:
    if codes:
        return [c.upper() for c in codes], ", ".join(c.upper() for c in codes)
    if region:
        match = next((k for k in REGIONS if k.lower() == region.lower()), None)
        if not match:
            raise ValueError(f"unknown region '{region}'. Known: {', '.join(REGIONS)}")
        states = REGIONS[match]
        label = match
    elif states:
        label = ", ".join(states)
    else:
        return [r["iata"] for r in rows], "all US primary commercial airports"
    st = {s.upper() for s in states}
    return [r["iata"] for r in rows if r["state"] in st], label


def _row_out(r: dict, s, used: set) -> dict:
    return {
        "rank": s.rank, "iata": r["iata"], "name": r["name"], "city": r["city"], "state": r["state"],
        "lat": r["lat"], "lon": r["lon"], "hub": r["hub"],
        "score": None if s.score is None else round(s.score, 1),
        "parts": {k: None if v is None else round(v, 1) for k, v in s.parts.items()},
        "metrics": {k: None if v is None else round(v, 4) for k, v in r["metrics"].items()},
        "metric_pcts": {k: None if v is None else round(v, 1) for k, v in s.metric_pcts.items()},
        "missing_parts": s.missing,
        "enplanements": {"latest": r["enp_latest"], "base": r["enp_base"]},
        "connecting_share": r["connecting_share"],
        "overridden": sorted(m for (i, m) in used if i == r["iata"]),
    }


def metric_info() -> dict:
    return {k: {"label": v[0], "unit": v[1], "sources": v[2], "kind": v[3]} for k, v in METRIC_INFO.items()}


# ---------- rank ----------
class RankArgs(BaseModel):
    region: str | None = Field(None, description=f"One of: {', '.join(REGIONS)}")
    states: list[str] | None = Field(None, description="Two-letter state codes, if no region fits")
    codes: list[str] | None = Field(None, description="Specific IATA codes to rank")
    weights: dict[str, float] | None = Field(
        None, description="Part weights, any scale: demand_growth, capacity_pressure, "
        "revenue_quality, feasibility. Default 30/35/20/15.")
    exclude: list[str] | None = Field(None, description="IATA codes to leave out")
    hub_sizes: list[str] | None = Field(
        None, description="Keep only these FAA hub sizes: L (large), M (medium), S (small), N (nonhub). "
        "Default for a region or states: L, M and S, since tiny seasonal airports distort a ranking.")
    top_n: int = Field(15, ge=1, le=100)
    include_overrides: bool = True


def rank_airports(region: str | None = None, states: list[str] | None = None,
                  codes: list[str] | None = None, weights: dict[str, float] | None = None,
                  exclude: list[str] | None = None, hub_sizes: list[str] | None = None,
                  top_n: int = 15, include_overrides: bool = True, save: bool = True) -> ToolResult:
    """Rank airports by the investment score (demand growth, capacity pressure, revenue quality,
    feasibility), computed in code. Use for 'which airports are strong candidates' questions.
    Saves a result set the analyst can re-weight without asking again."""
    rows, used, srcs = _universe(include_overrides)
    try:
        wanted, label = _codes_for(region, states, codes, rows)
    except ValueError as e:
        return ToolResult.fail(str(e))
    excl = {c.upper() for c in exclude or []}
    hubs = {h.upper() for h in hub_sizes} if hub_sizes else (None if codes else {"L", "M", "S"})
    hub_of = {r["iata"]: r["hub"] for r in rows}
    wanted = [c for c in wanted if c not in excl and (hubs is None or hub_of.get(c) in hubs)]
    w = {**DEFAULT_WEIGHTS, **(weights or {})}
    scored = score_airports(to_metrics(rows), w, only=wanted)
    by = {r["iata"]: r for r in rows}
    missing_codes = sorted(set(wanted) - set(by))
    out = [_row_out(by[s.iata], s, used) for s in scored][:top_n]
    params = {"region": region, "states": states, "codes": codes, "weights": w,
              "exclude": sorted(excl), "hub_sizes": sorted(hubs) if hubs else None, "top_n": top_n, "include_overrides": include_overrides}
    data = {"label": label, "rows": out, "weights": w, "part_labels": PART_LABELS,
            "metric_info": metric_info(), "not_found": missing_codes, "universe_size": len(rows)}
    title = f"{label} ranking" if label else "Ranking"
    rs = save_result_set("ranking", title, params, data, srcs) if save else None
    top = "; ".join(f"{r['rank']}. {r['iata']} {r['score']}" for r in out[:8])
    return ToolResult(summary=f"Ranked {len(out)} airports in {label}: {top}", data=data,
                      sources=srcs, assumptions=SCORE_ASSUMPTIONS, result_set_id=rs)


# ---------- compare ----------
class CompareArgs(BaseModel):
    codes: list[str] = Field(description="2 to 4 IATA codes", min_length=2, max_length=4)


def compare_airports(codes: list[str]) -> ToolResult:
    """Side-by-side metrics, score parts and passenger trend (2019-2025, indexed to 2019 = 100)
    for 2 to 4 airports. Use for 'compare X and Y' questions, including congestion."""
    codes = [c.upper() for c in codes]
    rows, used, srcs = _universe(True)
    by = {r["iata"]: r for r in rows}
    unknown = [c for c in codes if c not in by]
    if unknown:
        return ToolResult.fail(f"not US primary commercial airports in the data: {', '.join(unknown)}")
    scored = {s.iata: s for s in score_airports(to_metrics(rows), only=codes)}
    with connect() as conn:
        trend = query(conn, "SELECT a.iata, e.year, e.enplanements FROM enplanements e JOIN airports a "
                      f"ON a.faa_lid = e.faa_lid WHERE a.iata IN ({','.join(repr(c) for c in codes)}) "
                      "ORDER BY e.year")
        delays = query(conn, f"SELECT iata, avg_dep_delay_min, cancelled_share, flights FROM ontime "
                       f"WHERE year = {LATEST} AND iata IN ({','.join(repr(c) for c in codes)})")
    series: dict[str, dict[int, int]] = {}
    for t in trend:
        series.setdefault(t["iata"], {})[t["year"]] = t["enplanements"]
    idx = {c: {y: round(v / series[c][BASE] * 100, 1) for y, v in series[c].items()}
           for c in series if series[c].get(BASE)}
    dl = {d["iata"]: d for d in delays}
    airports = []
    for c in codes:
        r = by[c]
        row = _row_out(r, scored[c], used)
        row["avg_dep_delay_min"] = dl.get(c, {}).get("avg_dep_delay_min")
        row["cancelled_share"] = dl.get(c, {}).get("cancelled_share")
        row["departures"] = r["deps"]
        airports.append(row)
    data = {"airports": airports, "enplanements": series, "indexed_to_2019": idx,
            "metric_info": metric_info(), "part_labels": PART_LABELS}
    rs = save_result_set("comparison", " vs ".join(codes), {"codes": codes}, data, srcs)
    summ = "; ".join(
        f"{a['iata']}: pressure {a['parts']['capacity_pressure']}, LF {a['metrics']['load_factor']}, "
        f"delayed {a['metrics']['delayed_share']}, avg delay {a['avg_dep_delay_min']} min, "
        f"2025 vs 2019 index {idx.get(a['iata'], {}).get(LATEST)}" for a in airports)
    return ToolResult(summary=summ, data=data, sources=srcs, assumptions=SCORE_ASSUMPTIONS,
                      result_set_id=rs)


# ---------- metrics ----------
class MetricsArgs(BaseModel):
    codes: list[str] = Field(description="IATA codes", min_length=1, max_length=10)


def get_airport_metrics(codes: list[str]) -> ToolResult:
    """Raw metrics, percentiles and score parts for specific airports, without saving a result
    set. Use to explain a number or answer a lookup about one airport."""
    codes = [c.upper() for c in codes]
    rows, used, srcs = _universe(True)
    by = {r["iata"]: r for r in rows}
    scored = {s.iata: s for s in score_airports(to_metrics(rows), only=codes)}
    found = [_row_out(by[c], scored[c], used) for c in codes if c in by]
    missing = [c for c in codes if c not in by]
    if not found:
        return ToolResult.fail(f"no data for {', '.join(codes)}")
    return ToolResult(summary=f"metrics for {', '.join(a['iata'] for a in found)}",
                      data={"airports": found, "not_found": missing, "metric_info": metric_info()},
                      sources=srcs, assumptions=SCORE_ASSUMPTIONS)
