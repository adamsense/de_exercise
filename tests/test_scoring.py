import pytest

from backend.scoring import DEFAULT_WEIGHTS, AirportMetrics, score_airports
from backend.scoring.score import combine, percentiles


def m(iata, **v):
    base = {"pax_growth_since_2019": 0.1, "load_factor": 0.8, "delayed_share": 0.2,
            "long_haul_seat_share": 0.0, "intl_seat_share": 0.0, "hub_size": 0.33,
            "aip_grants_5y_usd": 1e7, "top_airline_seat_share": 0.5}
    return AirportMetrics(iata, {**base, **v})


def test_percentiles_ranks_and_ties():
    p = percentiles({"a": 1, "b": 2, "c": 2, "d": 3})
    assert p["a"] == 0 and p["d"] == 100
    assert p["b"] == p["c"] == 50


def test_percentiles_lower_is_better_and_missing():
    p = percentiles({"a": 1, "b": 3, "c": None}, higher_is_better=False)
    assert p == {"a": 100, "b": 0, "c": None}


def test_combine_rescales_missing_parts():
    parts = {"demand_growth": 80, "capacity_pressure": None, "revenue_quality": 40, "feasibility": 60}
    score, used, missing = combine(parts, DEFAULT_WEIGHTS)
    assert missing == ["capacity_pressure"]
    assert used["capacity_pressure"] == 0
    assert sum(used.values()) == pytest.approx(100)
    assert score == pytest.approx((80 * 30 + 40 * 20 + 60 * 15) / 65)


def test_all_parts_missing_gives_no_score():
    score, _, _ = combine(dict.fromkeys(DEFAULT_WEIGHTS), DEFAULT_WEIGHTS)
    assert score is None


def test_better_airport_ranks_first_and_ranks_are_dense():
    universe = [m("AAA", pax_growth_since_2019=0.4, load_factor=0.9), m("BBB"), m("CCC", load_factor=0.6)]
    ranked = score_airports(universe)
    assert ranked[0].iata == "AAA"
    assert [a.rank for a in ranked] == [1, 2, 3]


def test_score_is_stable_when_filtering_to_a_region():
    universe = [m(c, load_factor=lf) for c, lf in [("AAA", 0.9), ("BBB", 0.8), ("CCC", 0.7), ("DDD", 0.6)]]
    whole = {a.iata: a.score for a in score_airports(universe)}
    subset = {a.iata: a.score for a in score_airports(universe, only=["BBB", "DDD"])}
    assert subset == {"BBB": whole["BBB"], "DDD": whole["DDD"]}


def test_concentration_is_inverted():
    universe = [m("ONE", top_airline_seat_share=0.9), m("TWO", top_airline_seat_share=0.3)]
    by = {a.iata: a for a in score_airports(universe)}
    assert by["TWO"].parts["feasibility"] > by["ONE"].parts["feasibility"]


def test_reweighting_changes_order_without_new_data():
    universe = [m("GRW", pax_growth_since_2019=0.5, long_haul_seat_share=0.0),
                m("REV", pax_growth_since_2019=0.0, long_haul_seat_share=0.3, intl_seat_share=0.3)]
    demand_heavy = score_airports(universe, {**DEFAULT_WEIGHTS, "demand_growth": 100, "revenue_quality": 0})
    revenue_heavy = score_airports(universe, {**DEFAULT_WEIGHTS, "demand_growth": 0, "revenue_quality": 100})
    assert demand_heavy[0].iata == "GRW" and revenue_heavy[0].iata == "REV"
