import pytest

from backend.tools import ALL_TOOLS
from backend.tools.airports import (
    compare_airports,
    get_airport_metrics,
    rank_airports,
    resolve_places,
)
from backend.tools.base import load_result_set
from backend.tools.results import refine_ranking
from backend.tools.routes import route_distance_bands, top_routes
from backend.tools.sql import run_sql


def has_provenance(res):
    assert res.ok, res.error
    assert res.sources, "every data tool must return sources"
    assert all(s.as_of for s in res.sources)


def test_rank_region_and_provenance():
    res = rank_airports(region="New England")
    has_provenance(res)
    codes = [r["iata"] for r in res.data["rows"]]
    assert set(codes) == {"BOS", "BDL", "PWM"}
    assert [r["rank"] for r in res.data["rows"]] == [1, 2, 3]
    assert load_result_set(res.result_set_id)["kind"] == "ranking"


def test_rank_unknown_region_fails_soft():
    res = rank_airports(region="Atlantis")
    assert not res.ok and "unknown region" in res.error


def test_refine_excludes_and_keeps_scores():
    first = rank_airports(region="New England")
    scores = {r["iata"]: r["score"] for r in first.data["rows"]}
    res = refine_ranking(first.result_set_id, exclude=["PWM"])
    assert [r["iata"] for r in res.data["rows"]] == [c for c in
            [r["iata"] for r in first.data["rows"]] if c != "PWM"]
    assert all(r["score"] == scores[r["iata"]] for r in res.data["rows"])
    assert res.data["refines"] == first.result_set_id


def test_compare_indexes_to_2019():
    res = compare_airports(["LAX", "SNA"])
    has_provenance(res)
    assert res.data["indexed_to_2019"]["SNA"][2025] == pytest.approx(112.0)
    assert res.data["indexed_to_2019"]["LAX"][2025] < 100


def test_compare_rejects_unknown():
    assert not compare_airports(["LAX", "ZZZ"]).ok


def test_distance_bands_anchorage():
    res = route_distance_bands("ANC")
    has_provenance(res)
    assert res.data["long_haul_departure_share"] == pytest.approx(100 / 5000)
    assert sum(b["departure_share"] for b in res.data["bands"]) == pytest.approx(1, abs=1e-3)
    lower = route_distance_bands("ANC", long_haul_miles=1000)
    assert lower.data["long_haul_departure_share"] == pytest.approx(3100 / 5000)


def test_top_routes_load_factor():
    res = top_routes("BOS")
    has_provenance(res)
    assert res.data["routes"][0]["load_factor"] == pytest.approx(255_000 / 300_000, abs=1e-4)


def test_metrics_and_resolve():
    has_provenance(get_airport_metrics(["BOS"]))
    assert resolve_places("LA").data["default"] == "LAX"
    assert "New England" in resolve_places("new england").summary


@pytest.mark.parametrize("bad", ["DELETE FROM airports", "SELECT 1; DROP TABLE airports",
                                 "PRAGMA table_info(airports)", "UPDATE airports SET name='x'"])
def test_sql_is_read_only(bad):
    assert not run_sql(bad).ok


def test_sql_select_works():
    res = run_sql("SELECT iata FROM airports ORDER BY iata LIMIT 2")
    assert res.ok and res.data["rows"] == [{"iata": "ANC"}, {"iata": "BDL"}]


def test_tools_return_content_and_artifact():
    tool = next(t for t in ALL_TOOLS if t.name == "rank_airports")
    msg = tool.invoke({"type": "tool_call", "id": "1", "name": "rank_airports",
                       "args": {"region": "New England"}})
    assert "BOS" in msg.content and msg.artifact["result_set_id"].startswith("rs_")


def test_tool_crash_becomes_error_result():
    tool = next(t for t in ALL_TOOLS if t.name == "get_result_set")
    msg = tool.invoke({"type": "tool_call", "id": "1", "name": "get_result_set",
                       "args": {"result_set_id": "rs_missing"}})
    assert msg.artifact["ok"] is False
