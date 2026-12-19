"""Route-level tools over BTS T-100 segments."""

from pydantic import BaseModel, Field

from backend.data.db import connect, query
from backend.data.metrics import LATEST
from backend.scoring.model import LONG_HAUL_MILES

from .base import ToolResult, save_result_set, sources

DEFAULT_BANDS = [500, 1000, 2000, 3000]


class DistanceArgs(BaseModel):
    code: str = Field(description="IATA code of the origin airport")
    long_haul_miles: int = Field(LONG_HAUL_MILES, description="Threshold for 'long-haul'; "
                                 f"default {LONG_HAUL_MILES}. Change only if the analyst asks.")
    bands: list[int] = Field(default_factory=lambda: list(DEFAULT_BANDS),
                             description="Upper edges of distance bands in miles")


def route_distance_bands(code: str, long_haul_miles: int = LONG_HAUL_MILES,
                         bands: list[int] | None = None) -> ToolResult:
    """Share of scheduled passenger departures (and seats) from one airport by flight distance,
    and the long-haul share. Use for 'what percentage of flights are long-haul' questions."""
    code = code.upper()
    edges = sorted(set((bands or DEFAULT_BANDS) + [long_haul_miles]))
    with connect() as conn:
        segs = query(conn, "SELECT dest, dest_country, carrier_name, departures, seats, passengers, "
                     "distance_mi FROM route_segments WHERE origin = :o AND year = :y", o=code, y=LATEST)
        srcs = sources(conn, ["bts_t100"])
    if not segs:
        return ToolResult.fail(f"no scheduled passenger departures for {code} in {LATEST} T-100 data")
    dep_total = sum(s["departures"] for s in segs) or 1
    seat_total = sum(s["seats"] for s in segs) or 1
    pax_total = sum(s["passengers"] for s in segs) or 1

    def label(lo, hi):
        return f"Under {hi:,} mi" if lo == 0 else (f"Over {lo:,} mi" if hi is None else f"{lo:,} to {hi:,} mi")

    rows, lo = [], 0
    for hi in edges + [None]:
        inb = [s for s in segs if s["distance_mi"] > lo and (hi is None or s["distance_mi"] <= hi)] \
            if lo else [s for s in segs if s["distance_mi"] <= hi]
        d = sum(s["departures"] for s in inb)
        rows.append({"band": label(lo, hi), "min_mi": lo, "max_mi": hi, "departures": d,
                     "departure_share": round(d / dep_total, 4),
                     "seat_share": round(sum(s["seats"] for s in inb) / seat_total, 4),
                     "passenger_share": round(sum(s["passengers"] for s in inb) / pax_total, 4),
                     "long_haul": lo >= long_haul_miles})
        lo = hi
    lh = [s for s in segs if s["distance_mi"] > long_haul_miles]
    lh_share = sum(s["departures"] for s in lh) / dep_total
    lh_pax_share = sum(s["passengers"] for s in lh) / pax_total
    by_dest: dict[str, dict] = {}
    for s in lh:
        x = by_dest.setdefault(s["dest"], {"dest": s["dest"], "country": s["dest_country"],
                                           "distance_mi": s["distance_mi"], "departures": 0})
        x["departures"] += s["departures"]
    top_lh = sorted(by_dest.values(), key=lambda x: -x["departures"])[:10]
    data = {"airport": code, "year": LATEST, "long_haul_miles": long_haul_miles,
            "long_haul_departure_share": round(lh_share, 4), "total_departures": dep_total,
            "long_haul_passenger_share": round(lh_pax_share, 4), "total_passengers": pax_total,
            "bands": rows, "top_long_haul_routes": top_lh}
    rs = save_result_set("distance_bands", f"{code} distance bands", {"code": code,
                         "long_haul_miles": long_haul_miles, "bands": edges}, data, srcs)
    return ToolResult(
        summary=f"{code}: {lh_share:.1%} of {dep_total:,} scheduled passenger departures in {LATEST} "
        f"fly over {long_haul_miles:,} mi, carrying {lh_pax_share:.1%} of {pax_total:,} passengers",
        data=data, sources=srcs, result_set_id=rs,
        assumptions=[f"Long-haul = over {long_haul_miles:,} miles (definitions vary; 2,000 to 3,000 "
                     "miles are common).", "Scheduled passenger flights only (BTS T-100 class F); cargo and charter flights are not counted.",
                     "Counts departures performed, by segment (one takeoff to the next landing)."])


class TopRoutesArgs(BaseModel):
    code: str = Field(description="IATA code of the origin airport")
    limit: int = Field(15, ge=1, le=50)


def top_routes(code: str, limit: int = 15) -> ToolResult:
    """Busiest routes from one airport with seats, passengers and load factor per route. Use to
    explain demand or capacity pressure (full routes suggest unmet demand)."""
    code = code.upper()
    with connect() as conn:
        rows = query(conn, "SELECT dest, dest_country, SUM(departures) AS departures, SUM(seats) AS seats, "
                     "SUM(passengers) AS passengers, MAX(distance_mi) AS distance_mi, "
                     "COUNT(DISTINCT carrier) AS carriers FROM route_segments WHERE origin = :o AND year = :y "
                     "GROUP BY dest, dest_country ORDER BY passengers DESC LIMIT :n", o=code, y=LATEST, n=limit)
        srcs = sources(conn, ["bts_t100"])
    if not rows:
        return ToolResult.fail(f"no route data for {code}")
    for r in rows:
        r["load_factor"] = round(r["passengers"] / r["seats"], 4) if r["seats"] else None
    return ToolResult(summary=f"top {len(rows)} routes from {code}: " + ", ".join(
        f"{r['dest']} LF {r['load_factor']:.0%}" for r in rows[:8]), data={"airport": code, "routes": rows},
        sources=srcs, assumptions=["Load factor = passengers / seats, scheduled passenger service, "
                                   f"{LATEST}. Above about 85% means few empty seats at peak."])
