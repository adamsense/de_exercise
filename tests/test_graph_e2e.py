"""The whole graph and API flow with the scripted offline model: wiring, state and sessions."""

import asyncio

import pytest

from backend.config import get_settings
from backend.graph.llm import get_llm
from backend.graph.runner import open_graph, stream_turn


@pytest.fixture(autouse=True)
def fake_model(monkeypatch, tmp_path):
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    monkeypatch.setenv("TRACE_DIR", str(tmp_path / "traces"))
    get_settings.cache_clear()
    get_llm.cache_clear()
    yield
    get_llm.cache_clear()


def run(questions: list[str], session: str = "t1") -> list[dict]:
    async def go():
        answers = []
        async with open_graph() as graph:
            for q in questions:
                events = [e async for e in stream_turn(graph, session, q)]
                assert events[-1]["type"] == "answer", events[-1]
                answers.append({"answer": events[-1]["answer"],
                                "progress": [e["node"] for e in events if e["type"] == "progress"]})
        return answers
    return asyncio.run(go())


def test_rank_then_refine_then_explain():
    a, b, c = run(["Which airports in New England are strong candidates for terminal expansion?",
                   "Drop PWM", "Why is BDL second?"])
    assert a["progress"] == ["intake", "agent", "synthesizer", "reviewer"]
    first = a["answer"]["results"][0]
    assert first["action"] == "open" and first["kind"] == "ranking"
    assert a["answer"]["review"]["status"] == "passed"
    assert b["answer"]["results"][0]["action"] == "update"
    assert b["answer"]["results"][0]["replaces"] == first["id"]
    assert any(ch["kind"] == "reuse" for ch in c["answer"]["chips"])


def test_compare_resolves_aliases():
    (a,) = run(["Compare LA and Santa Ana airport congestion levels."], "t2")
    assert "LAX" in a["answer"]["paragraphs"][0] and "SNA" in a["answer"]["paragraphs"][0]


def test_out_of_scope_stops_at_intake():
    (a,) = run(["What's a good pasta recipe?"], "t3")
    assert a["progress"] == ["intake"]
    assert a["answer"]["intent"] == "out_of_scope"


def test_trace_file_written():
    (a,) = run(["What is the percentage of long haul flights out of Anchorage airport?"], "t4")
    from pathlib import Path
    assert Path(a["answer"]["trace_file"]).read_text().count('"event": "node"') >= 4


def test_playbook_follows_question_type():
    (a,) = run(["What is the percentage of long haul flights out of Anchorage airport?"], "t5")
    assert any(t["detail"] == "playbook: route-analysis" for t in a["answer"]["trace"])


def test_planner_chains_two_playbooks():
    (a,) = run(["Rank New England airports, then explain the demand gap at BOS"], "t6")
    assert a["progress"][:3] == ["intake", "planner", "agent"]
    trace = [t["detail"] for t in a["answer"]["trace"]]
    assert "playbook: rank-candidates then demand-gap-analysis" in trace
    kinds = {r["kind"] for r in a["answer"]["results"]}
    assert {"ranking", "demand_gap"} <= kinds


def _resume(session: str, accept: list[str]) -> dict:
    from backend.graph.runner import stream_resume

    async def go():
        async with open_graph() as graph:
            return [e async for e in stream_resume(graph, session, {"accept": accept})][-1]
    return asyncio.run(go())


def test_web_value_waits_for_the_analyst_then_reranks():
    (a,) = run(["Rank New England airports using the newer web figure for PWM growth"], "t7")
    pending = a["answer"]["pending"]
    assert [p["iata"] for p in pending] == ["PWM"]
    first = next(r for r in a["answer"]["results"] if r["kind"] == "ranking")
    from backend.tools.base import load_result_set
    assert not any(r["overridden"] for r in load_result_set(first["id"])["data"]["rows"])

    done = _resume("t7", [pending[0]["id"]])
    ans = done["answer"]
    assert ans["overrides"]["accepted"] == [pending[0]["id"]] and not ans.get("pending")
    upd = next(r for r in ans["results"] if r["action"] == "update")
    rows = load_result_set(upd["id"])["data"]["rows"]
    assert next(r for r in rows if r["iata"] == "PWM")["overridden"] == ["pax_growth_since_2019"]


def test_declined_web_value_changes_nothing():
    run(["Rank New England airports using the newer web figure for PWM growth"], "t8")
    ans = _resume("t8", [])["answer"]
    assert ans["overrides"]["accepted"] == [] and "Kept the official data" in ans["paragraphs"][-1]
