"""Demand gap signals: proxies for demand an airport cannot serve. Pure functions, no I/O.

No public data counts travellers who could not fly, so the gap is read from three proxies:
how full the planes are, how late they leave, and whether passengers grew faster than seats.
"""

from .score import percentiles

MIN_BASE = 50_000  # seats or passengers in 2019; below this, growth figures mean little
SIGNALS = ("load_factor", "delayed_share", "pax_minus_seat_growth")


def _growth(new: float | None, old: float | None) -> float | None:
    return (new / old - 1) if new is not None and old and old >= MIN_BASE else None


def signals_for(r: dict) -> dict[str, float | None]:
    """r: seats and passengers for base and latest year, plus delayed_share."""
    seat_g = _growth(r.get("seats_latest"), r.get("seats_base"))
    pax_g = _growth(r.get("pax_latest"), r.get("pax_base"))
    lf = (r["pax_latest"] / r["seats_latest"]) if r.get("seats_latest") else None
    lf_base = (r["pax_base"] / r["seats_base"]) if r.get("seats_base") else None
    return {"load_factor": lf, "load_factor_base": lf_base, "seat_growth": seat_g, "pax_growth": pax_g,
            "pax_minus_seat_growth": (pax_g - seat_g) if pax_g is not None and seat_g is not None else None,
            "delayed_share": r.get("delayed_share")}


def demand_gap(universe: list[dict], codes: list[str]) -> list[dict]:
    """Signals and their percentile among the universe for each code. A signal at or above the 75th
    percentile counts as pointing to unmet demand; the verdict counts how many do."""
    sig = {r["iata"]: signals_for(r) for r in universe}
    pct = {s: percentiles({k: v[s] for k, v in sig.items()}) for s in SIGNALS}
    out = []
    for c in codes:
        if c not in sig:
            continue
        high = [s for s in SIGNALS if (pct[s][c] or 0) >= 75]
        known = [s for s in SIGNALS if pct[s][c] is not None]
        out.append({"iata": c, "signals": sig[c],
                    "percentiles": {s: None if pct[s][c] is None else round(pct[s][c], 1) for s in SIGNALS},
                    "high_signals": high, "signals_known": len(known),
                    "verdict": ("strong" if len(high) >= 2 else "some" if high else "weak")
                    if known else "unknown"})
    return out
