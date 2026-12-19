"""Ask one question from the terminal: uv run python -m backend.graph.cli "question" [--session id]"""

import argparse
import asyncio
import json
import re

from .runner import open_graph, stream_turn


def render(ans: dict) -> str:
    out = []
    if ans.get("scope"):
        out.append(f"[{ans['scope']}]")
    for p in ans.get("paragraphs", []):
        out.append(re.sub(r"<[^>]+>", "", re.sub(r"\{(\d+):([^}]*)\}", r"\2[\1]", p)))
    for i, n in enumerate(ans.get("notes", []), 1):
        out.append(f"  {i}. ({n['kind'] or 'scope'}) {n['text']}")
    if ans.get("chips"):
        out.append("Sources: " + ", ".join(c["label"] for c in ans["chips"]))
    if ans.get("results"):
        out.append("Results: " + ", ".join(f"{r['id']} {r['title']} ({r['action']})" for r in ans["results"]))
    out.append(f"Review: {json.dumps(ans.get('review'))}")
    return "\n".join(out)


async def main(question: str, session: str) -> None:
    async with open_graph() as graph:
        async for ev in stream_turn(graph, session, question):
            if ev["type"] == "progress":
                print(f"· {ev['label']}: {ev['detail']}")
            elif ev["type"] == "answer":
                print("\n" + render(ev["answer"]))
                print(f"\ntrace: {ev['answer']['trace_file']}")
            else:
                print(ev["message"], f"\ntrace: {ev['trace_file']}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--session", default="cli")
    a = ap.parse_args()
    asyncio.run(main(a.question, a.session))
