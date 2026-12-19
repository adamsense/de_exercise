"""Investment score: pure, deterministic functions. No I/O, no LLM. See docs/design.md."""

from .model import DEFAULT_WEIGHTS, PARTS, AirportMetrics, ScoredAirport, Weights
from .score import part_scores, rank, score_airports

__all__ = ["DEFAULT_WEIGHTS", "PARTS", "AirportMetrics", "ScoredAirport", "Weights",
           "part_scores", "rank", "score_airports"]
