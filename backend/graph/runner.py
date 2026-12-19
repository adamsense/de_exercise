"""Run one analyst turn: stream node progress, write a local trace log, return the answer.

Used by the API (streaming to the UI) and the CLI (debugging one question).
"""

import datetime as dt
import json
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command

from backend.config import get_settings
from backend.tools.base import current_session

from .build import build_graph

NODE_LABELS = {"intake": "Reading the question", "planner": "Planning", "agent": "Gathering data",
               "synthesizer": "Writing the answer", "reviewer": "Checking the answer",
               "confirm": "Applying your decision"}


@asynccontextmanager
async def open_graph():
    """A compiled graph with the SQLite checkpointer (sessions survive restarts)."""
    async with AsyncSqliteSaver.from_conn_string(str(get_settings().db_path)) as saver:
        yield build_graph(saver)


def _trace_file(session_id: str, run_id: str) -> Path:
    p = get_settings().trace_dir / session_id / f"{run_id}.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


async def stream_turn(graph, session_id: str, question: str) -> AsyncIterator[dict]:
    """Yields {"type": "progress"|"answer"|"error", ...} events for a new question."""
    async for ev in _run(graph, session_id, {"messages": [HumanMessage(question)]}, question):
        yield ev


async def stream_resume(graph, session_id: str, decision: dict) -> AsyncIterator[dict]:
    """Continue a turn paused for the analyst (web values to accept or decline)."""
    async for ev in _run(graph, session_id, Command(resume=decision), f"(analyst decision) {decision}"):
        yield ev


async def _run(graph, session_id: str, graph_input, label: str) -> AsyncIterator[dict]:
    run_id = dt.datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    trace_path = _trace_file(session_id, run_id)
    token = current_session.set(session_id)
    config = {"configurable": {"thread_id": session_id}, "recursion_limit": 30}
    t0 = time.time()
    try:
        with trace_path.open("w") as log:
            log.write(json.dumps({"event": "question", "question": label, "session": session_id}) + "\n")
            async for chunk in graph.astream(graph_input, config, stream_mode="updates"):
                for node, update in chunk.items():
                    if node.startswith("__"):
                        continue
                    log.write(json.dumps({"event": "node", "node": node, "t": round(time.time() - t0, 2),
                                          "update": update}, default=str) + "\n")
                    last = (update or {}).get("trace") or [{}]
                    yield {"type": "progress", "node": node, "label": NODE_LABELS.get(node, node),
                           "detail": last[-1].get("detail", "")}
            snap = await graph.aget_state(config)
            answer = dict(snap.values.get("answer") or {})
            if snap.interrupts:  # paused in the confirm node: the UI shows a card per proposal
                answer["pending"] = snap.interrupts[0].value["proposals"]
            answer["run_id"] = run_id
            answer["trace_file"] = str(trace_path)
            log.write(json.dumps({"event": "answer", "answer": answer, "t": round(time.time() - t0, 2)},
                                 default=str) + "\n")
        yield {"type": "answer", "answer": answer}
    except Exception as e:  # noqa: BLE001 - any failure ends as an honest message, never a crash
        with trace_path.open("a") as log:
            log.write(json.dumps({"event": "error", "error": repr(e)}) + "\n")
        yield {"type": "error", "message": f"Something went wrong: {type(e).__name__}: {e}",
               "trace_file": str(trace_path)}
    finally:
        current_session.reset(token)
