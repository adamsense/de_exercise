"""A scripted stand-in for the model, for offline tests and UI work: LLM_PROVIDER=fake.

It reads the same prompts the real model gets and answers with simple rules. It exists to test
the graph's wiring, tools, state and API without spending tokens; it says nothing about answer
quality. Golden evals (`make evals`) run against the real model.
"""

import json
import re
import uuid

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.runnables import RunnableLambda

from backend.data.regions import CITY_ALIASES, REGIONS

from .state import Answer, Intake, Note, Plan, Reasoning, Review


def _latest(messages) -> str:
    text = next((m.content for m in reversed(messages) if isinstance(m, HumanMessage)), "")
    m = re.search(r"(?:Latest message|Analyst's question|Question): <untrusted>(.*?)</untrusted>", text, re.DOTALL)
    return (m.group(1) if m else text).strip()


def _places(q: str) -> list[str]:
    low = q.lower()
    found = [r for r in REGIONS if r.lower() in low]
    found += [a for a in sorted(CITY_ALIASES, key=len, reverse=True)
              if re.search(rf"\b{re.escape(a)}\b", low) and not any(a in f.lower() for f in found)]
    found += re.findall(r"\b[A-Z]{3}\b", q)
    return found


def _intake(messages) -> Intake:
    q = _latest(messages)
    low = q.lower()
    ctx = messages[-1].content
    last_rs = (re.findall(r"- (rs_\w+): ranking", ctx) or [None])[-1]
    aviation = re.search(r"airport|flight|passeng|terminal|congest|hub|long.haul|demand|[A-Z]{3}", q)
    if not aviation and not re.search(r"drop|weight|why", low):
        return Intake(intent="out_of_scope", question_type="other", multi_part=False, wants_live_data=False,
                      decline_reason="not about airports")
    if last_rs and re.search(r"\b(drop|remove|exclude|weight)\b", low):
        return Intake(intent="refinement", question_type="rank", places=_places(q), result_set_id=last_rs,
                      multi_part=False, wants_live_data=False)
    if last_rs and low.startswith("why"):
        return Intake(intent="explanation", question_type="rank", places=_places(q), result_set_id=last_rs,
                      multi_part=False, wants_live_data=False)
    qt = ("compare" if re.search(r"compar|\bvs\b|versus", low) else
          "route_share" if re.search(r"percent|share|long.haul", low) else
          "demand_gap" if "unmet" in low else "rank")
    return Intake(intent="new_question", question_type=qt, places=_places(q), multi_part=" then " in low,
                  wants_live_data="live" in low)


def _tool_calls(messages) -> list[dict]:
    ctx = messages[1].content
    it = json.loads(re.search(r"Intake reading: (\{.*?\})\n", ctx).group(1))
    places = it["places"]
    codes = [CITY_ALIASES.get(p.lower(), [p.upper()])[0] for p in places if p not in REGIONS]
    call = lambda name, **args: {"name": name, "args": args, "id": "call_" + uuid.uuid4().hex[:8]}
    if it["intent"] == "refinement":
        low = _latest(messages).lower()
        if "weight" in low:
            return [call("refine_ranking", result_set_id=it["result_set_id"], weights={"revenue_quality": 40})]
        return [call("refine_ranking", result_set_id=it["result_set_id"], exclude=codes)]
    if it["intent"] == "explanation":
        return [call("get_result_set", result_set_id=it["result_set_id"])]
    match it["question_type"]:
        case "compare":
            return [call("compare_airports", codes=codes[:4])]
        case "route_share":
            return [call("route_distance_bands", code=codes[0] if codes else "ANC")]
        case "demand_gap":
            code = codes[0] if codes else "SFO"
            return [call("demand_gap_signals", code=code),
                    call("search_documents", query=f"{code} capacity constraints", airports=[code])]
    region = next((p for p in places if p in REGIONS), None)
    if "web figure" in _latest(messages).lower():  # a newer number from the web: propose, never apply
        return [call("rank_airports", region=region),
                call("propose_override", iata="PWM", metric="pax_growth_since_2019", value=0.25,
                     source_url="https://example.org/pwm-2026", publisher="Example News", published="2026-11",
                     quote="Passenger traffic is up 25% on 2019.")]
    if "chains playbooks" in messages[0].content:  # a chained plan: rank, then the gap at a named airport
        return [call("rank_airports", region=region), call("demand_gap_signals", code=codes[0] if codes else "BOS")]
    return [call("rank_airports", region=region) if region else call("rank_airports", codes=codes or None)]


def _answer(messages) -> Answer:
    text = messages[-1].content
    m = re.search(r"Tool results: <untrusted>(.*?)</untrusted>", text, re.DOTALL)
    results = json.loads(m.group(1)) if m else []
    ok = [r for r in results if r.get("ok")]
    if not ok:
        errs = "; ".join(r.get("error") or "" for r in results) or "no data"
        return Answer(scope="", paragraphs=[f"<b>I couldn't get the data.</b> {errs}"], notes=[],
                      reasoning=Reasoning(understanding="", data_used="", method="", result="", caveats=errs))
    first = ok[0]
    src = (first.get("sources") or ["scope"])[0]
    assumption = (first.get("assumptions") or ["Scope as shown in the workspace."])[0]
    return Answer(
        scope="Covered: the airports and data named in the tool results. (Offline test model.)",
        paragraphs=[f"<b>{first['summary']}</b>", "Details are in the {1:workspace} tab."],
        notes=[Note(text=assumption, basis=src)],
        reasoning=Reasoning(understanding="fake model", data_used=src, method=first["tool"],
                            result=first["summary"], caveats=assumption),
        follow_ups=["Drop Portland", "Why is BDL second?", "Compare LA and Santa Ana congestion levels"],
    )


def _plan(messages) -> Plan:
    q = messages[-1].content.lower()
    books = ["rank-candidates"] + (["demand-gap-analysis"] if "demand" in q or "gap" in q else [])
    return Plan(steps=["rank the region", "check the demand gap"][:len(books)] or ["answer"], playbooks=books)


class FakeChatModel:
    """Implements the three calls the graph makes: invoke, bind_tools, with_structured_output."""

    def invoke(self, messages, *_, **__):
        return AIMessage("I rank and compare US airports. (Offline test model.)")

    def bind_tools(self, _tools):
        def run(messages):
            if any(isinstance(m, ToolMessage) for m in messages):
                return AIMessage("Gathered the data.")
            return AIMessage("", tool_calls=_tool_calls(messages))
        return RunnableLambda(run)

    def with_structured_output(self, schema, **_):
        handlers = {Intake: _intake, Plan: _plan,
                    Answer: _answer, Review: lambda m: Review(ok=True)}
        return RunnableLambda(handlers[schema])
