"""Inputs and outputs of the scoring functions."""

from dataclasses import dataclass, field

# Part -> metrics that feed it, and whether a higher metric value is better for the investor.
PARTS: dict[str, dict[str, bool]] = {
    "demand_growth": {"pax_growth_since_2019": True},
    "capacity_pressure": {"load_factor": True, "delayed_share": True},
    "revenue_quality": {"long_haul_seat_share": True, "intl_seat_share": True, "hub_size": True},
    "feasibility": {"aip_grants_5y_usd": True, "top_airline_seat_share": False},
}

PART_LABELS = {
    "demand_growth": "Demand growth",
    "capacity_pressure": "Capacity pressure",
    "revenue_quality": "Revenue quality",
    "feasibility": "Feasibility",
}

Weights = dict[str, float]
DEFAULT_WEIGHTS: Weights = {
    "demand_growth": 30, "capacity_pressure": 35, "revenue_quality": 20, "feasibility": 15,
}

LONG_HAUL_MILES = 3000  # stated assumption, shown in every answer that uses it
HUB_SIZE = {"L": 1.0, "M": 2 / 3, "S": 1 / 3, "N": 0.0}


@dataclass(frozen=True)
class AirportMetrics:
    iata: str
    values: dict[str, float | None]  # metric name -> raw value; None = missing


@dataclass
class ScoredAirport:
    iata: str
    score: float | None  # 0..100, None when every part is missing
    parts: dict[str, float | None]  # part -> 0..100 percentile score
    metric_pcts: dict[str, float | None]  # metric -> 0..100 percentile
    weights_used: Weights  # after rescaling for missing parts
    missing: list[str] = field(default_factory=list)  # parts with no data
    rank: int | None = None
