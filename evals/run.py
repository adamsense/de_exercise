"""Run the golden questions through the real graph and check each answer in code.

    make evals                         # all questions (calls the model, costs tokens)
    uv run python -m evals.run --id sfo_gap
    LLM_PROVIDER=fake uv run python -m evals.run   # check the harness itself, offline

Writes evals/results/<time>.md and .json, and copies the report to latest.md.
"""

import argparse
import asyncio
import datetime as dt
import json
import re
from pathlib import Path

import yaml

from backend.config import get_settings
from backend.graph.llm import model_name
from backend.graph.runner import open_graph, stream_turn
from backend.tools.base import load_result_set

HERE = Path(__file__).parent
RESULTS = HERE / "results"


def _codes(result_ids: list[str]) -> list[str]:
    """Airports in the first ranking or comparison the answer opened."""
    for rid in result_ids:
        rs = load_result_set(rid)
        if rs and rs["kind"] in ("ranking", "comparison"):
            rows = rs["data"].get("rows") or rs["data"].get("airports") or []
            return [r["iata"] for r in rows]
    return []


def check(expect: dict, answer: dict, state: dict) -> list[str]:
    """The facts that are wrong or missing; empty means pass."""
    fails = []
    tools = [r["tool"] for r in state.get("tool_results") or []]
    text = " ".join(answer.get("paragraphs", []) + [n["text"] for n in answer.get("notes", [])]).lower()
    results = answer.get("results") or []
    srcs = {s["id"] for r in state.get("tool_results") or [] for s in r["result"].get("sources", [])}
    if "intent" in expect and answer.get("intent") != expect["intent"]:
        fails.append(f"intent {answer.get('intent')}, expected {expect['intent']}")
    if "playbooks" in expect and state.get("playbooks") != expect["playbooks"]:
        fails.append(f"playbooks {state.get('playbooks')}, expected {expect['playbooks']}")
    fails += [f"tool {t} not called" for t in expect.get("tools", []) if t not in tools]
    fails += [f"tool {t} should not be called" for t in expect.get("no_tools", []) if t in tools]
    kinds = {r.get("kind") for r in results}
    fails += [f"no {k} view opened" for k in expect.get("result_kinds", []) if k not in kinds]
    if "codes" in expect or "not_codes" in expect:
        got = _codes([r["id"] for r in results] or ([state["intake"].get("result_set_id")] if state.get("intake") else []))
        fails += [f"{c} missing from result" for c in expect.get("codes", []) if c not in got]
        fails += [f"{c} should not be in result" for c in expect.get("not_codes", []) if c in got]
    fails += [f"answer doesn't mention '{w}'" for w in expect.get("mentions", []) if str(w).lower() not in text]
    if expect.get("any_of") and not any(str(w).lower() in text for w in expect["any_of"]):
        fails.append(f"answer mentions none of {expect['any_of']}")
    fails += [f"source {s} not used" for s in expect.get("sources", []) if s not in srcs]
    status = (answer.get("review") or {}).get("status")
    if expect.get("reviewer") == "passed" and status != "passed":
        fails.append(f"reviewer status {status}")
    if expect.get("reviewer") == "not_flagged" and status == "flagged":
        fails.append("reviewer flagged the answer")
    return fails


async def run(cases: list[dict], tag: str) -> list[dict]:
    out = []
    async with open_graph() as graph:
        for c in cases:
            sid = f"eval-{tag}-{c['session']}"
            t0 = dt.datetime.now()
            events = [e async for e in stream_turn(graph, sid, c["question"])]
            last = events[-1]
            state = (await graph.aget_state({"configurable": {"thread_id": sid}})).values
            if last["type"] != "answer":
                fails, answer = [f"error: {last.get('message')}"], {}
            else:
                answer = last["answer"]
                fails = check(c.get("expect", {}), answer, state)
            secs = (dt.datetime.now() - t0).total_seconds()
            out.append({"id": c["id"], "question": c["question"], "pass": not fails, "fails": fails,
                        "seconds": round(secs, 1), "trace_file": answer.get("trace_file"),
                        "answer": " ".join(answer.get("paragraphs", []))[:600]})
            print(f"{'PASS' if not fails else 'FAIL'}  {c['id']:<16} {secs:5.1f}s  {'; '.join(fails)}", flush=True)
    return out


def report(rows: list[dict], model: str) -> str:
    n = sum(r["pass"] for r in rows)
    lines = [f"# Eval run {dt.datetime.now():%Y-%m-%d %H:%M}", "", f"Model: {model}. Passed {n} of {len(rows)}.", "",
             "| Question | Result | What was wrong | Time |", "|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['id']} | {'pass' if r['pass'] else '**fail**'} | {'; '.join(r['fails']) or ''} | {r['seconds']}s |")
    lines += ["", "Traces: `traces/eval-<tag>-<session>/`. Debug a failure with the debug-agent-run skill."]
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", nargs="*", help="question ids; earlier questions in the same session run too")
    args = ap.parse_args()
    cases = yaml.safe_load((HERE / "golden.yaml").read_text())
    if args.id:
        sessions = {c["session"]: i for i, c in enumerate(cases) if c["id"] in args.id}  # last wanted per session
        cases = [c for i, c in enumerate(cases) if c["session"] in sessions and i <= sessions[c["session"]]]
    tag = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    rows = asyncio.run(run(cases, tag))
    s = get_settings()
    model = f"{s.llm_provider}:{model_name()}" if s.llm_provider != "fake" else "fake (offline harness check)"
    RESULTS.mkdir(exist_ok=True)
    md = report(rows, model)
    (RESULTS / f"{tag}.md").write_text(md)
    (RESULTS / f"{tag}.json").write_text(json.dumps(rows, indent=2))
    (RESULTS / "latest.md").write_text(md)
    print(re.sub(r"\n\|.*", "", md.split("\n\n")[1]))


if __name__ == "__main__":
    main()
