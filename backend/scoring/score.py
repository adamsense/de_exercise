"""Percentile normalisation against all US commercial airports, then a weighted sum.

Percentiles are taken over the full universe, not just the airports in a question, so an
airport's score is the same whether the analyst asks about New England or the whole country.
"""

from collections.abc import Iterable

from .model import DEFAULT_WEIGHTS, PARTS, AirportMetrics, ScoredAirport, Weights


def percentiles(values: dict[str, float | None], higher_is_better: bool = True) -> dict[str, float | None]:
    """Mid-rank percentile, 0..100. Ties share a value; missing stays None."""
    present = {k: v for k, v in values.items() if v is not None}
    n = len(present)
    out: dict[str, float | None] = {k: None for k in values}
    if n == 0:
        return out
    ordered = sorted(present.values())
    for k, v in present.items():
        below = sum(1 for x in ordered if x < v)
        equal = sum(1 for x in ordered if x == v)
        pct = 100.0 if n == 1 else 100.0 * (below + (equal - 1) / 2) / (n - 1)
        out[k] = pct if higher_is_better else 100.0 - pct
    return out


def part_scores(universe: Iterable[AirportMetrics]) -> dict[str, tuple[dict, dict]]:
    """iata -> (part scores, metric percentiles). A part is the mean of its available metrics."""
    airports = list(universe)
    metric_pct: dict[str, dict[str, float | None]] = {a.iata: {} for a in airports}
    for metrics in PARTS.values():
        for m, up in metrics.items():
            pct = percentiles({a.iata: a.values.get(m) for a in airports}, up)
            for iata, p in pct.items():
                metric_pct[iata][m] = p
    result = {}
    for iata, pcts in metric_pct.items():
        parts = {}
        for part, metrics in PARTS.items():
            vals = [pcts[m] for m in metrics if pcts[m] is not None]
            parts[part] = sum(vals) / len(vals) if vals else None
        result[iata] = (parts, pcts)
    return result


def combine(parts: dict[str, float | None], weights: Weights) -> tuple[float | None, Weights, list[str]]:
    """Weighted sum of the parts; missing parts drop out and the other weights are rescaled."""
    missing = [p for p, v in parts.items() if v is None]
    live = {p: max(0.0, float(weights.get(p, 0))) for p in parts if p not in missing}
    total_w = sum(live.values())
    if total_w == 0:
        return None, {p: 0.0 for p in parts}, missing
    used = {p: (live.get(p, 0.0) / total_w * 100) for p in parts}
    score = sum(parts[p] * live[p] for p in live) / total_w
    return score, used, missing


def score_airports(
    universe: Iterable[AirportMetrics], weights: Weights | None = None, only: Iterable[str] | None = None
) -> list[ScoredAirport]:
    """Score `only` (default: all) against the whole universe, highest first."""
    w = weights or DEFAULT_WEIGHTS
    keep = {c.upper() for c in only} if only is not None else None
    out = []
    for iata, (parts, pcts) in part_scores(universe).items():
        if keep is not None and iata not in keep:
            continue
        s, used, missing = combine(parts, w)
        out.append(ScoredAirport(iata, s, parts, pcts, used, missing))
    return rank(out)


def rank(scored: list[ScoredAirport]) -> list[ScoredAirport]:
    scored.sort(key=lambda a: (a.score is None, -(a.score or 0), a.iata))
    for i, a in enumerate(scored, 1):
        a.rank = i if a.score is not None else None
    return scored
