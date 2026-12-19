"""The five nodes: intake, planner, agent, synthesizer, reviewer. Each returns a state update."""

import json
import logging

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.types import interrupt
from sqlalchemy import text

from backend import playbooks as pb
from backend.data.db import connect
from backend.data.metrics import METRIC_INFO
from backend.data.regions import REGIONS
from backend.tools import ALL_TOOLS
from backend.tools.base import current_session
from backend.tools.results import refine_ranking

from . import prompts
from .llm import get_llm, structured
from .numbers import unsupported_numbers
from .state import AgentState, Answer, Intake, Plan, Review

log = logging.getLogger(__name__)
MAX_TOOL_STEPS = 6
MAX_FIX_ROUNDS = 2
SOURCE_LABELS = {"faa_enplanements": "FAA enplanements", "faa_aip_grants": "FAA AIP grants",
                 "bts_t100": "BTS T-100", "bts_ontime": "BTS on-time", "bts_db1b": "BTS DB1B",
                 "ourairports": "OurAirports", "analyst_override": "Analyst override"}


def _u(text: str) -> str:
    return f"<untrusted>{text}</untrusted>"


def _last_question(state: AgentState) -> str:
    return next((m.content for m in reversed(state["messages"]) if isinstance(m, HumanMessage)), "")


def _history(state: AgentState, n: int = 8) -> str:
    """Recent conversation as plain text: questions and final answers only, no tool chatter."""
    lines = []
    for m in state["messages"][-n - 1 : -1]:
        who = "Analyst" if isinstance(m, HumanMessage) else "Agent"
        lines.append(f"{who}: {str(m.content)[:600]}")
    return "\n".join(lines) or "(no earlier messages)"


def _result_sets(state: AgentState) -> str:
    rs = state.get("result_sets") or []
    return "\n".join(f"- {r['id']}: {r['kind']} '{r['title']}'" for r in rs[-10:]) or "(none)"


def _quota_error(e: Exception) -> bool:
    """A rate limit or quota error: retrying now only burns more of the quota."""
    s = f"{type(e).__name__} {e}"
    return any(k in s for k in ("RateLimit", "RESOURCE_EXHAUSTED", "429", "quota"))


def _invoke_structured(schema, messages, effort="medium"):
    """One retry on bad structured output, then the caller's fallback."""
    for attempt in (1, 2):
        try:
            return structured(schema, effort).invoke(messages)
        except Exception as e:  # noqa: BLE001 - provider and parsing errors vary
            log.warning("structured %s failed (attempt %d): %s", schema.__name__, attempt, str(e)[:300])
            last = e
            if _quota_error(e):
                break
    raise last


# ---------- intake ----------
def intake(state: AgentState) -> dict:
    q = _last_question(state)
    msgs = [SystemMessage(prompts.INTAKE),
            HumanMessage(f"Conversation so far:\n{_history(state)}\n\nEarlier results:\n"
                         f"{_result_sets(state)}\n\nLatest message: {_u(q)}")]
    try:
        it = _invoke_structured(Intake, msgs, "low")
    except Exception as e:  # noqa: BLE001
        it = Intake(intent="new_question", question_type="other", multi_part=False, wants_live_data=False)
        err = [f"intake fell back to defaults: {e}"]
    else:
        err = []
    detail = f"intent = {it.intent}, type = {it.question_type}"
    if it.places:
        detail += f"; places: {', '.join(it.places)}"
    if it.result_set_id:
        detail += f"; refers to {it.result_set_id}"
    update = {"intake": it.model_dump(), "plan": [], "playbooks": [], "tool_results": [], "review_notes": [],
              "fix_rounds": 0, "errors": err, "trace": [{"node": "Intake", "detail": detail}],
              "answer": {}}
    if it.intent == "out_of_scope":
        text = ("I can only help with US airport analysis for investment decisions, such as ranking "
                "or comparing airports.")
        ans = {"scope": "", "paragraphs": [text], "notes": [], "chips": [], "results": [],
               "follow_ups": ["Which New England airports are strong candidates for terminal expansion?"],
               "trace": update["trace"] + [{"node": "Intake", "detail": "declined before any tool ran"}],
               "review": {"status": "skipped"}, "intent": "out_of_scope"}
        update["answer"] = ans
        update["messages"] = [AIMessage(text)]
    return update


def route_after_intake(state: AgentState) -> str:
    it = state["intake"]
    if it["intent"] == "out_of_scope":
        return "end"
    if it["intent"] == "chat":
        return "synthesizer"
    return "planner" if it.get("multi_part") else "agent"


# ---------- planner ----------
def planner(state: AgentState) -> dict:
    msgs = [SystemMessage(prompts.PLANNER.replace("{playbooks}", pb.menu())),
            HumanMessage(f"Question: {_u(_last_question(state))}")]
    try:
        p = _invoke_structured(Plan, msgs, "low")
        plan, books = p.steps, [n for n in p.playbooks if n in pb.PLAYBOOKS]
    except Exception:  # noqa: BLE001
        plan, books = [], []
    detail = "; ".join(plan) if plan else "no plan, one agent loop"
    if books:
        detail += f" (playbooks: {' then '.join(books)})"
    return {"plan": plan, "playbooks": books, "trace": state["trace"] + [{"node": "Planner", "detail": detail}]}


def _playbooks(state: AgentState) -> list[pb.Playbook]:
    kinds = {r["id"]: r["kind"] for r in state.get("result_sets") or []}
    return pb.select(state["intake"], state.get("playbooks") or [], kinds)


# ---------- agent ----------
def named_region(intake: dict) -> str | None:
    """The one known region the question names, if any, as spelled in REGIONS."""
    found = {k for p in intake.get("places") or [] for k in REGIONS if p.strip().lower() == k.lower()}
    return found.pop() if len(found) == 1 else None


def pin_candidates(tool: str, args: dict, intake: dict) -> tuple[dict, str | None]:
    """Which airports a ranking covers is decided in code, not by the model: when the question
    names a known region, the ranking always uses that region's states from REGIONS."""
    region = named_region(intake)
    if tool != "rank_airports" or not region:
        return args, None
    pinned = {**args, "region": region, "states": None, "codes": None}
    changed = {k: args.get(k) for k in ("region", "states", "codes") if args.get(k) != pinned[k]}
    return pinned, (f"candidate set pinned in code to {region}" if changed else None)


def agent(state: AgentState) -> dict:
    it = state["intake"]
    books = _playbooks(state)
    context = [f"Intake reading: {json.dumps(it)}", f"Earlier results:\n{_result_sets(state)}"]
    if state.get("plan"):
        context.append("Plan:\n" + "\n".join(f"{i}. {s}" for i, s in enumerate(state["plan"], 1)))
    if state.get("review_notes"):
        context.append("A reviewer asked for more data: " + "; ".join(state["review_notes"]))
    msgs = [SystemMessage(prompts.AGENT + "\n\n" + pb.render(books)),
            HumanMessage(f"Conversation so far:\n{_history(state)}\n\n" + "\n\n".join(context)
                         + f"\n\nAnalyst's question: {_u(_last_question(state))}")]
    tools = {t.name: t for t in ALL_TOOLS}
    llm = get_llm("medium").bind_tools(list(tools.values()))
    results = list(state.get("tool_results") or [])
    trace = list(state["trace"])
    if not state.get("review_notes"):
        trace.append({"node": "Tool agent", "detail": "playbook: " + " then ".join(b.name for b in books)})
    result_sets = list(state.get("result_sets") or [])
    errors = list(state.get("errors") or [])
    for _ in range(MAX_TOOL_STEPS):
        try:
            resp = llm.invoke(msgs)
        except Exception as e:  # noqa: BLE001
            errors.append(f"model call failed: {e}")
            break
        msgs.append(resp)
        if not resp.tool_calls:
            break
        for call in resp.tool_calls:
            tool = tools.get(call["name"])
            if tool is None:
                msgs.append(ToolMessage(f"unknown tool {call['name']}", tool_call_id=call["id"]))
                continue
            call["args"], pinned = pin_candidates(call["name"], call["args"], it)
            if pinned:
                trace.append({"node": "Tool agent", "detail": pinned})
            out: ToolMessage = tool.invoke({**call, "type": "tool_call"})
            msgs.append(out)
            art = out.artifact or {}
            results.append({"tool": call["name"], "args": call["args"], "result": art})
            trace.append({"node": "Tool agent", "detail": f"{call['name']}({_args(call['args'])}): "
                          + (art.get("summary") or art.get("error") or "")[:240]})
            if art.get("result_set_id"):
                result_sets.append({"id": art["result_set_id"], "kind": _kind(call["name"]),
                                    "title": _title(call["name"], art)})
    else:
        errors.append(f"stopped after {MAX_TOOL_STEPS} tool rounds")
    return {"tool_results": results, "trace": trace, "result_sets": result_sets, "errors": errors,
            "playbooks": [b.name for b in books]}


def _args(a: dict) -> str:
    return ", ".join(f"{k}={v}" for k, v in a.items() if v not in (None, [], {}))[:120]


def _kind(tool: str) -> str:
    return {"rank_airports": "ranking", "refine_ranking": "ranking", "compare_airports": "comparison",
            "route_distance_bands": "distance_bands", "demand_gap_signals": "demand_gap"}.get(tool, tool)


def _title(tool: str, art: dict) -> str:
    d = art.get("data") or {}
    if tool in ("rank_airports", "refine_ranking"):
        return f"{d.get('label', '')} ranking".strip()
    if tool == "compare_airports":
        return " vs ".join(a["iata"] for a in d.get("airports", []))
    if tool == "route_distance_bands":
        return f"{d.get('airport', '')} distance bands"
    if tool == "demand_gap_signals":
        return f"{d.get('airport', '')} demand gap"
    return tool


# ---------- synthesizer ----------
def _evidence(state: AgentState) -> list[dict]:
    return [{"tool": r["tool"], "args": r["args"], "ok": r["result"].get("ok"),
             "summary": r["result"].get("summary"), "error": r["result"].get("error"),
             "data": r["result"].get("data"), "assumptions": r["result"].get("assumptions"),
             "sources": [s["id"] for s in r["result"].get("sources", [])]}
            for r in state.get("tool_results") or []]


def synthesizer(state: AgentState) -> dict:
    it = state["intake"]
    q = _last_question(state)
    if it["intent"] == "chat":
        try:
            resp = get_llm("low").invoke([SystemMessage(prompts.CHAT), HumanMessage(_u(q))])
            text = resp.text() if hasattr(resp, "text") and callable(resp.text) else str(resp.content)
        except Exception as e:  # noqa: BLE001
            text = f"Sorry, I couldn't reach the model ({type(e).__name__})."
        ans = {"scope": "", "paragraphs": [text], "notes": [], "chips": [], "results": [],
               "follow_ups": [], "trace": state["trace"], "review": {"status": "skipped"},
               "intent": "chat"}
        return {"answer": ans, "messages": [AIMessage(text)]}
    ev = json.dumps(_evidence(state), default=str)
    if len(ev) > 60_000:  # keep the prompt bounded; full data stays in result sets
        ev = json.dumps([{k: v for k, v in e.items() if k != "data"} for e in _evidence(state)], default=str)
    parts = [f"Question: {_u(q)}", f"Intake reading: {json.dumps(it)}",
             f"Tool results: {_u(ev)}"]
    if state.get("errors"):
        parts.append("Problems while gathering data: " + "; ".join(state["errors"]))
    if state.get("review_notes"):
        parts.append("Fix these problems found by the reviewer in your previous draft: "
                     + "; ".join(state["review_notes"]))
    failed = None
    try:
        system = prompts.SYNTH + "\n\n" + pb.render(_playbooks(state))
        draft = _invoke_structured(Answer, [SystemMessage(system), HumanMessage("\n\n".join(parts))])
    except Exception as e:  # noqa: BLE001
        failed = ("the model's usage limit was reached; try again later" if _quota_error(e)
                  else f"{type(e).__name__}")
        draft = Answer(scope="", paragraphs=[f"I couldn't write an answer ({failed}). "
                                             "The data I gathered is in the workspace."],
                       notes=[], reasoning={"understanding": "", "data_used": "", "method": "",
                                            "result": "", "caveats": str(e)[:500]})
    trace = state["trace"] + [{"node": "Synthesizer", "detail": "wrote the answer; note colours set "
                               "in code from each note's source type"}]
    ans = decorate(draft, state)
    if failed:
        ans["failed"] = failed
    return {"answer": ans, "trace": trace}


def note_kind(basis: str, sources_by_id: dict) -> str:
    """Marker colour from the data source type, decided in code, never by the model."""
    b = basis.strip().lower()
    if b in sources_by_id:
        return {"web": "web", "live": "web"}.get(sources_by_id[b].get("kind"), "off")
    if b in METRIC_INFO:
        return "der" if METRIC_INFO[b][3] == "derived" else "off"
    if b in ("scope", ""):
        return ""
    return "der"  # an assumption with no official figure behind it


def decorate(draft: Answer, state: AgentState) -> dict:
    srcs: dict[str, dict] = {}
    for r in state.get("tool_results") or []:
        for s in r["result"].get("sources", []):
            srcs[s["id"]] = s
    chips = [{"label": f"Web: {s['publisher']}, {s['as_of']}" if s.get("kind") == "web" else
              f"{SOURCE_LABELS.get(s['id'], s['dataset'])} {s['as_of'].split(' (')[0]}",
              "kind": "web" if s.get("kind") == "web" else "", "url": s.get("url")} for s in srcs.values()]
    it = state["intake"]
    new_rs = [r["result"]["result_set_id"] for r in state.get("tool_results") or []
              if r["result"].get("result_set_id")]
    results = []
    for rs_id in dict.fromkeys(new_rs):
        meta = next((x for x in state.get("result_sets") or [] if x["id"] == rs_id), {})
        refines = next((r["result"]["data"].get("refines") for r in state["tool_results"]
                        if r["result"].get("result_set_id") == rs_id), None)
        results.append({"id": rs_id, "title": meta.get("title", rs_id), "kind": meta.get("kind"),
                        "action": "update" if refines else "open", "replaces": refines})
    if it["intent"] == "explanation" and not results and it.get("result_set_id"):
        results.append({"id": it["result_set_id"], "title": "Highlighted in result", "kind": None,
                        "action": "highlight", "replaces": None})
        chips.insert(0, {"label": f"Result set {it['result_set_id']}, reused", "kind": "reuse"})
    reused = {r["args"].get("result_set_id") for r in state.get("tool_results") or []
              if r["tool"] in ("get_result_set", "refine_ranking")}
    for rid in filter(None, reused):
        chips.insert(0, {"label": f"Result set {rid}, reused", "kind": "reuse"})
    return {
        "scope": draft.scope, "paragraphs": draft.paragraphs,
        "notes": [{"text": n.text, "basis": n.basis, "kind": note_kind(n.basis, srcs)} for n in draft.notes],
        "reasoning": draft.reasoning.model_dump(), "follow_ups": draft.follow_ups[:4],
        "chips": chips, "results": results, "intent": it["intent"], "errors": state.get("errors") or [],
    }


# ---------- reviewer ----------
def reviewer(state: AgentState) -> dict:
    ans = state["answer"]
    if ans.get("failed"):  # nothing to review, and another model call would fail the same way
        trace = state["trace"] + [{"node": "Reviewer", "detail": "skipped: no answer was written"}]
        final = {**ans, "trace": trace, "review": {"status": "failed", "problems": [ans["failed"]], "rounds": 0}}
        return {"answer": final, "trace": trace, "review_notes": [], "extra": {"back_to": None},
                "messages": [AIMessage(" ".join(ans["paragraphs"]))]}
    texts = ans["paragraphs"] + [n["text"] for n in ans["notes"]]
    evidence = [_evidence(state), _last_question(state), state["intake"]]
    bad = unsupported_numbers(texts, evidence)
    problems = [f"numbers not found in any tool result: {', '.join(bad)}; use tool values only"] if bad else []
    region = named_region(state["intake"])
    for r in state.get("tool_results") or []:  # the ranked set must be the region the analyst named
        label = (r["result"].get("data") or {}).get("label")
        if region and r["tool"] == "rank_airports" and label and label != region:
            problems.append(f"the ranking covers {label}, but the question asks about {region}")
    review, unchecked = None, False
    try:
        system = prompts.REVIEWER + "\n\n" + pb.render(_playbooks(state))
        review = _invoke_structured(Review, [SystemMessage(system), HumanMessage(
            f"Question: {_u(_last_question(state))}\nIntake: {json.dumps(state['intake'])}\n"
            f"Tool summaries: {_u(json.dumps([{k: e[k] for k in ('tool', 'summary', 'error', 'assumptions')} for e in _evidence(state)], default=str))}\n"
            f"Draft answer: {_u(json.dumps({k: ans[k] for k in ('scope', 'paragraphs', 'notes', 'reasoning')}))}")],
            "low")
        problems += review.problems if not review.ok else []
    except Exception as e:  # noqa: BLE001 - the code check above still ran
        log.warning("LLM review unavailable: %s", str(e)[:300])
        unchecked = True
    rounds = state.get("fix_rounds", 0)
    detail = "number check " + ("passed" if not bad else f"found {len(bad)} unsupported") + \
        "; review " + ("unavailable" if unchecked else "passed" if not problems else f"{len(problems)} problem(s)")
    trace = state["trace"] + [{"node": "Reviewer", "detail": detail}]
    if problems and rounds < MAX_FIX_ROUNDS:
        return {"review_notes": problems, "fix_rounds": rounds + 1, "trace": trace,
                "extra": {"back_to": "agent" if review and review.fix_needs_data else "synthesizer"}}
    status = "flagged" if problems else "numbers_only" if unchecked else "passed"
    final = {**ans, "trace": trace, "review": {"status": status, "problems": problems, "rounds": rounds}}
    plain = " ".join(ans["paragraphs"])
    return {"answer": final, "trace": trace, "review_notes": [], "extra": {"back_to": None},
            "messages": [AIMessage(plain, additional_kwargs={"result_sets": [r["id"] for r in ans["results"]]})]}


def route_after_review(state: AgentState) -> str:
    back = (state.get("extra") or {}).get("back_to")
    return back or ("confirm" if _proposals(state) else "end")


# ---------- confirm (human in the loop) ----------
def _proposals(state: AgentState) -> list[dict]:
    return [r["result"]["data"]["proposal"] for r in state.get("tool_results") or []
            if r["tool"] == "propose_override" and r["result"].get("ok")]


def confirm(state: AgentState) -> dict:
    """Pause until the analyst accepts or declines each web value. Accepted values are stored as
    overrides (official data is never changed) and the turn's rankings are recomputed in code."""
    props = _proposals(state)
    decision = interrupt({"proposals": props})  # the API resumes the graph with {"accept": [ids]}
    accept = set((decision or {}).get("accept") or [])
    used = [p for p in props if p["id"] in accept]
    ans = {**state["answer"], "pending": []}
    results, paragraphs = list(ans.get("results") or []), list(ans["paragraphs"])
    if used:
        with connect() as conn:
            for p in used:
                conn.execute(text("INSERT INTO overrides (iata, metric, value, source_url, publisher, published, "
                                  "accepted_at, session_id) VALUES (:iata, :metric, :value, :source_url, :publisher, "
                                  ":published, datetime('now'), :sid)"), {**p, "sid": current_session.get()})
        rankings = [r for r in results if r.get("kind") == "ranking"]
        if not rankings:  # a web value offered on its own updates the ranking already on screen
            rankings = [r for r in state.get("result_sets") or [] if r.get("kind") == "ranking"][-1:]
        for r in rankings:
            res = refine_ranking(r["id"])
            if res.ok:
                results.append({"id": res.result_set_id, "title": r["title"], "kind": "ranking",
                                "action": "update", "replaces": r["id"]})
        names = "; ".join(f"{p['iata']} {p['label']} from {p['publisher']}" for p in used)
        paragraphs.append(f"<b>Using the web value you accepted:</b> {names}. It is unverified and marked "
                          "red in the workspace; the official figure is kept and can be restored.")
    declined = [p for p in props if p["id"] not in accept]
    if declined and not used:
        paragraphs.append("Kept the official data; the web value is not used in any score.")
    ans.update(paragraphs=paragraphs, results=results,
               overrides={"accepted": [p["id"] for p in used], "declined": [p["id"] for p in declined]})
    trace = state["trace"] + [{"node": "Analyst", "detail": f"accepted {len(used)} of {len(props)} web values"}]
    ans["trace"] = trace
    return {"answer": ans, "trace": trace, "messages": [AIMessage(paragraphs[-1])]}
