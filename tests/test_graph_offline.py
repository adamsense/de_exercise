"""Graph logic that needs no model: routing, marker colours, the reviewer's number check."""

from langchain_core.messages import HumanMessage

from backend.graph import nodes
from backend.graph.build import build_graph


def state_with(paragraphs, rounds=0):
    return {
        "messages": [HumanMessage("Which New England airports are strong candidates?")],
        "intake": {"intent": "new_question", "question_type": "rank", "places": ["New England"]},
        "tool_results": [{"tool": "rank_airports", "args": {"region": "New England"},
                          "result": {"ok": True, "summary": "1. BOS 76.0", "data": {"rows": [
                              {"iata": "BOS", "score": 76.0, "metrics": {"load_factor": 0.8712}}]},
                              "sources": [{"id": "bts_t100", "kind": "official"}], "assumptions": []}}],
        "answer": {"scope": "", "paragraphs": paragraphs, "notes": [], "reasoning": {}, "results": []},
        "trace": [], "fix_rounds": rounds,
    }


def no_llm_review(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("no model in tests")
    monkeypatch.setattr(nodes, "_invoke_structured", boom)


def test_reviewer_catches_planted_number(monkeypatch):
    no_llm_review(monkeypatch)
    out = nodes.reviewer(state_with(["<b>BOS leads with 76</b>, load factor 93%."]))
    assert out["extra"]["back_to"] == "synthesizer"
    assert "93%" in out["review_notes"][0]


def test_reviewer_without_model_says_numbers_only(monkeypatch):
    no_llm_review(monkeypatch)  # supported numbers, but the second check couldn't run: never "passed"
    out = nodes.reviewer(state_with(["<b>BOS leads with 76</b>, load factor 87%."]))
    assert out["answer"]["review"]["status"] == "numbers_only"


def test_reviewer_skips_an_answer_that_failed(monkeypatch):
    no_llm_review(monkeypatch)
    st = state_with(["I couldn't write an answer."])
    st["answer"]["failed"] = "the model's usage limit was reached; try again later"
    out = nodes.reviewer(st)
    assert out["answer"]["review"]["status"] == "failed" and not out["review_notes"]


def test_quota_errors_are_not_retried():
    assert nodes._quota_error(RuntimeError("429 RESOURCE_EXHAUSTED quota exceeded"))
    assert not nodes._quota_error(ValueError("bad JSON"))


def test_reviewer_flags_after_two_rounds(monkeypatch):
    no_llm_review(monkeypatch)
    out = nodes.reviewer(state_with(["load factor 93%"], rounds=2))
    assert out["answer"]["review"]["status"] == "flagged"


def test_note_colour_comes_from_source_type():
    srcs = {"bts_t100": {"kind": "official"}, "web_1": {"kind": "web"}}
    assert nodes.note_kind("bts_t100", srcs) == "off"
    assert nodes.note_kind("web_1", srcs) == "web"
    assert nodes.note_kind("load_factor", srcs) == "der"
    assert nodes.note_kind("scope", srcs) == ""


def test_routing():
    assert nodes.route_after_intake({"intake": {"intent": "out_of_scope"}}) == "end"
    assert nodes.route_after_intake({"intake": {"intent": "chat"}}) == "synthesizer"
    assert nodes.route_after_intake({"intake": {"intent": "new_question", "multi_part": True}}) == "planner"
    assert nodes.route_after_intake({"intake": {"intent": "refinement", "multi_part": False}}) == "agent"


def test_graph_compiles():
    assert set(build_graph().get_graph().nodes) >= {"intake", "planner", "agent", "synthesizer", "reviewer"}


def test_region_question_pins_the_candidate_set():
    it = {"places": ["new england"]}
    args, note = nodes.pin_candidates("rank_airports", {"states": ["MA", "CT"], "top_n": 5}, it)
    assert args == {"region": "New England", "states": None, "codes": None, "top_n": 5} and note
    same, none = nodes.pin_candidates("rank_airports", {"region": "New England"}, it)
    assert same["region"] == "New England" and none is None
    assert nodes.pin_candidates("compare_airports", {"codes": ["LAX"]}, it) == ({"codes": ["LAX"]}, None)
    assert nodes.pin_candidates("rank_airports", {"codes": ["BOS"]}, {"places": ["Boston"]})[1] is None


def test_reviewer_flags_a_ranking_of_the_wrong_set(monkeypatch):
    no_llm_review(monkeypatch)
    st = state_with(["<b>BOS leads with 76</b>."], rounds=2)
    st["tool_results"][0]["result"]["data"]["label"] = "MA, CT"
    out = nodes.reviewer(st)
    assert out["answer"]["review"]["status"] == "flagged"
    assert "New England" in out["answer"]["review"]["problems"][0]


def test_model_settings_problems_are_one_clear_line(monkeypatch):
    from backend.config import Settings
    from backend.graph import llm

    def check(**env):  # settings from these values only, not from the developer's .env
        monkeypatch.setattr(llm, "get_settings", lambda: Settings(_env_file=None, **env))
        return llm.config_problem(), llm.model_name()

    assert check(llm_provider="openai", llm_api_key="k") == (None, "gpt-6.2-sol")
    assert "LLM_API_KEY is empty" in check(llm_provider="openai")[0]
    assert "doesn't fit LLM_PROVIDER anthropic" in check(llm_provider="anthropic", llm_api_key="k", llm_model="gpt-6.2-sol")[0]
    assert "unknown" in check(llm_provider="claude")[0]
    assert check(llm_provider="ollama", llm_model="llama4") == (None, "llama4")
