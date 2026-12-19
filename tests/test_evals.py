"""The eval checks themselves: a right answer passes, each kind of wrong answer is caught."""

import yaml

from evals.run import HERE, check

STATE = {"tool_results": [{"tool": "route_distance_bands", "result": {"sources": [{"id": "bts_t100"}]}}],
         "playbooks": ["route-analysis"], "intake": {}}
ANSWER = {"intent": "new_question", "paragraphs": ["<b>2.8%</b> of ANC departures fly over 3,000 miles."],
          "notes": [{"text": "Passenger flights only; cargo is not counted."}],
          "results": [{"id": "rs_x", "kind": "distance_bands"}], "review": {"status": "passed"}}
EXPECT = {"playbooks": ["route-analysis"], "tools": ["route_distance_bands"], "result_kinds": ["distance_bands"],
          "mentions": ["3,000", "cargo"], "sources": ["bts_t100"], "reviewer": "passed"}


def test_right_answer_passes():
    assert check(EXPECT, ANSWER, STATE) == []


def test_each_gap_is_reported():
    bad = {**ANSWER, "notes": [], "review": {"status": "flagged"}, "results": []}
    fails = check({**EXPECT, "no_tools": ["route_distance_bands"]}, bad, {**STATE, "playbooks": ["default"]})
    joined = " | ".join(fails)
    for part in ("playbooks", "should not be called", "no distance_bands view", "'cargo'", "reviewer status"):
        assert part in joined


def test_golden_file_is_well_formed():
    cases = yaml.safe_load((HERE / "golden.yaml").read_text())
    assert len(cases) >= 10 and len({c["id"] for c in cases}) == len(cases)
    assert any(len(c["expect"].get("playbooks", [])) > 1 for c in cases), "one question must chain playbooks"
