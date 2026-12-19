"""Runtime playbooks: every file parses, has the agreed sections, and selection picks the right one."""

import pytest

from backend.playbooks import DEFAULT, PLAYBOOKS, for_question_type, select
from backend.tools import ALL_TOOLS

SECTIONS = ["## When", "## Tools", "## Output", "## Reasoning steps", "## Assumptions to state", "## Done when"]


@pytest.mark.parametrize("name", list(PLAYBOOKS))
def test_playbook_has_every_section(name):
    body = PLAYBOOKS[name].body
    positions = [body.find(s) for s in SECTIONS]
    assert all(p >= 0 for p in positions), f"{name} lacks a section"
    assert positions == sorted(positions), f"{name} sections out of order"


@pytest.mark.parametrize("name", list(PLAYBOOKS))
def test_playbook_names_only_real_tools(name):
    tools = PLAYBOOKS[name].body.split("## Tools", 1)[1].split("##", 1)[0]
    known = {t.name for t in ALL_TOOLS} | {"search_documents"}
    args = {a for t in ALL_TOOLS for a in t.args}
    named = {w.strip(".,():") for w in tools.split() if "_" in w} - args
    assert named <= known, named - known


@pytest.mark.parametrize("qt,name", [("rank", "rank-candidates"), ("compare", "compare-airports"),
                                     ("route_share", "route-analysis"), ("demand_gap", "demand-gap-analysis"),
                                     ("other", DEFAULT)])
def test_question_type_picks_playbook(qt, name):
    assert for_question_type(qt).name == name


def test_follow_up_uses_the_result_kind():
    it = {"intent": "refinement", "question_type": "other", "result_set_id": "rs_1"}
    assert [p.name for p in select(it, [], {"rs_1": "ranking"})] == ["rank-candidates"]


def test_plan_chain_wins_and_unknown_names_drop():
    it = {"intent": "new_question", "question_type": "rank"}
    got = select(it, ["rank-candidates", "nope", "demand-gap-analysis"], {})
    assert [p.name for p in got] == ["rank-candidates", "demand-gap-analysis"]


def test_anchorage_cargo_caveat_kept():
    assert "cargo" in PLAYBOOKS["route-analysis"].body.lower()
    assert "estimated" in PLAYBOOKS["demand-gap-analysis"].body
