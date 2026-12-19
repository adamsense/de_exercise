"""Raw airport metrics, computed in SQL from the source tables. Scoring turns these into scores."""

from sqlalchemy import Connection

from backend.data.db import query
from backend.scoring.model import HUB_SIZE, LONG_HAUL_MILES, AirportMetrics

LATEST, BASE = 2025, 2019
MIN_BASE_ENPLANEMENTS = 10_000  # below this, growth % is noise from a tiny base

# metric -> (label, unit, source ids, kind). kind drives the marker colour in the UI:
# official = published figure, derived = calculated in code from official data, web = unverified.
METRIC_INFO = {
    "pax_growth_since_2019": ("Passenger growth 2019-2025", "pct", ["faa_enplanements"], "derived"),
    "load_factor": ("Load factor (passengers / seats)", "pct", ["bts_t100"], "derived"),
    "delayed_share": ("Departures 15+ min late", "pct", ["bts_ontime"], "official"),
    "long_haul_seat_share": (f"Seats on flights over {LONG_HAUL_MILES:,} mi", "pct", ["bts_t100"], "derived"),
    "intl_seat_share": ("Seats to foreign airports", "pct", ["bts_t100"], "derived"),
    "hub_size": ("FAA hub size (L=1, M=0.67, S=0.33, N=0)", "ratio", ["faa_enplanements"], "official"),
    "aip_grants_5y_usd": ("AIP grants FY2022-2026", "usd", ["faa_aip_grants"], "official"),
    "top_airline_seat_share": ("Largest airline's seat share", "pct", ["bts_t100"], "derived"),
}

UNIVERSE_SQL = f"""
WITH e AS (
  SELECT faa_lid,
         MAX(CASE WHEN year = {LATEST} THEN enplanements END) AS enp_latest,
         MAX(CASE WHEN year = {BASE} THEN enplanements END)   AS enp_base,
         MAX(CASE WHEN year = {LATEST} THEN hub END)          AS hub
  FROM enplanements GROUP BY faa_lid
),
seg AS (
  SELECT origin,
         SUM(seats) AS seats, SUM(passengers) AS pax, SUM(departures) AS deps,
         SUM(CASE WHEN distance_mi > {LONG_HAUL_MILES} THEN seats ELSE 0 END) AS lh_seats,
         SUM(CASE WHEN dest_country <> 'US' THEN seats ELSE 0 END) AS intl_seats
  FROM route_segments WHERE year = {LATEST} GROUP BY origin
),
car AS (
  SELECT origin, MAX(s) AS top_seats FROM (
    SELECT origin, carrier, SUM(seats) AS s FROM route_segments WHERE year = {LATEST}
    GROUP BY origin, carrier) GROUP BY origin
),
g AS (SELECT faa_lid, SUM(total_usd) AS aip FROM aip_grants GROUP BY faa_lid)
SELECT a.iata, a.name, a.city, a.state, a.lat, a.lon, e.hub, e.enp_latest, e.enp_base,
       seg.seats, seg.pax, seg.deps, seg.lh_seats, seg.intl_seats, car.top_seats,
       o.delayed_share, o.avg_dep_delay_min, o.flights AS ontime_flights,
       COALESCE(g.aip, 0) AS aip, c.connecting_share
FROM airports a
JOIN e ON e.faa_lid = a.faa_lid
LEFT JOIN seg ON seg.origin = a.iata
LEFT JOIN car ON car.origin = a.iata
LEFT JOIN ontime o ON o.iata = a.iata AND o.year = {LATEST}
LEFT JOIN g ON g.faa_lid = a.faa_lid
LEFT JOIN connecting c ON c.iata = a.iata
WHERE e.hub IN ('L', 'M', 'S', 'N') AND e.enp_latest IS NOT NULL
"""


def _ratio(a, b):
    return (a / b) if a is not None and b else None


def metrics_from_row(r: dict) -> dict[str, float | None]:
    base_ok = r["enp_base"] is not None and r["enp_base"] >= MIN_BASE_ENPLANEMENTS
    return {
        "pax_growth_since_2019": (r["enp_latest"] / r["enp_base"] - 1) if base_ok else None,
        "load_factor": _ratio(r["pax"], r["seats"]),
        "delayed_share": r["delayed_share"],
        "long_haul_seat_share": _ratio(r["lh_seats"], r["seats"]),
        "intl_seat_share": _ratio(r["intl_seats"], r["seats"]),
        "hub_size": HUB_SIZE.get(r["hub"]),
        "aip_grants_5y_usd": float(r["aip"]),
        "top_airline_seat_share": _ratio(r["top_seats"], r["seats"]),
    }


def load_universe(conn: Connection) -> list[dict]:
    """All US primary commercial airports (FAA hub L/M/S/N) with raw columns and metrics."""
    rows = query(conn, UNIVERSE_SQL)
    for r in rows:
        r["metrics"] = metrics_from_row(r)
    return rows


def apply_overrides(rows: list[dict], overrides: list[dict]) -> set[tuple[str, str]]:
    """Replace metrics with analyst overrides in place; returns which (iata, metric) were overridden."""
    by = {r["iata"]: r for r in rows}
    used = set()
    for o in overrides:
        if o["iata"] in by and o["metric"] in by[o["iata"]]["metrics"]:
            by[o["iata"]]["metrics"][o["metric"]] = o["value"]
            used.add((o["iata"], o["metric"]))
    return used


def to_metrics(rows: list[dict]) -> list[AirportMetrics]:
    return [AirportMetrics(r["iata"], r["metrics"]) for r in rows]
