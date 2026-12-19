"""Example chat sessions that ship with the repo, so a fresh clone opens with real conversations.

Each file in `examples/` is one conversation. The model's side of it (how the question is read,
which tools to call with which arguments, the written answer, the review) is scripted in the file.
Everything else runs for real: the graph, the tools, every number and score, the reviewer's code
checks, the result sets the workspace opens, and the pause for a web value.

    uv run python -m backend.data.examples record   # run examples/*.yaml, write the snapshot file
    uv run python -m backend.data.examples load     # load the snapshot file (make setup does this)
"""

import asyncio
import base64
import datetime as dt
import gzip
import json
import sys
from collections import deque
from pathlib import Path

import yaml
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from sqlalchemy import text

from backend.config import get_settings
from backend.data.db import connect, query
from backend.data.snapshot import SNAPSHOT

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "examples"
OUT = SNAPSHOT / "examples.json.gz"
TABLES = ("sessions", "turns", "result_sets", "overrides")


# ---------- the scripted model ----------
class ScriptedModel:
    """Answers each model call from a queue of scripted steps, in the order the graph asks."""

    def __init__(self):
        self.steps: deque = deque()
        self.session = ""

    def _next(self, key: str):
        if not self.steps or key not in self.steps[0]:
            got = list(self.steps[0]) if self.steps else "nothing"
            raise RuntimeError(f"[{self.session}] the graph asked for '{key}', the script has {got}")
        return _resolve(self.steps.popleft()[key], self.session)

    def invoke(self, messages, *_, **__):
        return AIMessage(self._next("chat"))

    def bind_tools(self, _tools):
        def run(_messages):
            if self.steps and "tools" in self.steps[0]:
                calls = self._next("tools")
                return AIMessage("", tool_calls=[{"name": c["name"], "args": c.get("args") or {},
                                                  "id": f"call_{i}"} for i, c in enumerate(calls)])
            return AIMessage("I have the data I need.")
        return RunnableLambda(run)

    def with_structured_output(self, schema, **_):
        key = {"Intake": "intake", "Plan": "plan", "Answer": "answer", "Review": "review"}[schema.__name__]
        return RunnableLambda(lambda _m: schema.model_validate(self._next(key)))


def _resolve(value, session: str):
    """'$rs:ranking' in a script means the session's latest result set of that kind."""
    if isinstance(value, str) and value.startswith("$rs:"):
        with connect() as conn:
            rows = query(conn, "SELECT id FROM result_sets WHERE session_id = :s AND kind = :k "
                         "ORDER BY created_at DESC, rowid DESC LIMIT 1", s=session, k=value[4:])
        if not rows:
            raise RuntimeError(f"[{session}] no {value[4:]} result yet")
        return rows[0]["id"]
    if isinstance(value, dict):
        return {k: _resolve(v, session) for k, v in value.items()}
    if isinstance(value, list):
        return [_resolve(v, session) for v in value]
    return value


# ---------- record ----------
async def _record(paths: list[Path]) -> list[str]:
    from backend.api.main import now
    from backend.graph import llm, nodes
    from backend.graph.runner import open_graph, stream_resume, stream_turn

    model = ScriptedModel()
    llm.get_llm.cache_clear()
    nodes.get_llm = llm.get_llm = lambda *_a, **_k: model  # structured() reads llm.get_llm
    ids = []
    async with open_graph() as graph:
        for path in paths:
            spec = yaml.safe_load(path.read_text())
            sid = "ex_" + path.stem
            _delete([sid])
            model.session = sid
            with connect() as conn:
                conn.execute(text("INSERT INTO sessions (id, title, created_at, updated_at) VALUES (:i, :t, :n, :n)"),
                             {"i": sid, "t": spec["title"], "n": now()})
            for idx, turn in enumerate(spec["turns"]):
                model.steps = deque(turn["model"])
                ans = await _last_answer(stream_turn(graph, sid, turn["ask"]))
                if turn.get("decide"):
                    ids_ = [p["id"] for p in ans.get("pending") or []] if turn["decide"] == "accept_all" else []
                    ans = await _last_answer(stream_resume(graph, sid, {"accept": ids_}))
                if model.steps:
                    raise RuntimeError(f"[{sid}] turn {idx}: unused script steps {list(model.steps)}")
                status = (ans.get("review") or {}).get("status")
                if status not in ("passed", "skipped", None):
                    raise RuntimeError(f"[{sid}] turn {idx}: review {status}: {ans['review'].get('problems')}")
                with connect() as conn:
                    conn.execute(text("INSERT INTO turns VALUES (:s, :i, :q, :a, :n)"),
                                 {"s": sid, "i": idx, "q": turn["ask"], "a": json.dumps(ans, default=str), "n": now()})
                    conn.execute(text("UPDATE sessions SET updated_at = :n WHERE id = :i"), {"n": now(), "i": sid})
                print(f"{sid} turn {idx}: {status or 'no review'}: {ans['paragraphs'][0][:90]}")
            _save_tabs(sid)
            ids.append(sid)
    return ids


def _save_tabs(sid: str) -> None:
    """Open the workspace tabs the analyst would have open after the chat, as the UI saves them."""
    tabs: list[dict] = []
    with connect() as conn:
        turns = query(conn, "SELECT idx, answer_json FROM turns WHERE session_id = :s ORDER BY idx", s=sid)
        for t in turns:
            for r in json.loads(t["answer_json"]).get("results") or []:
                old = next((x for x in tabs if x["id"] == r.get("replaces")), None)
                if r["action"] == "update" and old:
                    old.update(id=r["id"], updated=True)
                elif r["action"] == "open" and not any(x["id"] == r["id"] for x in tabs):
                    tabs.append({"id": r["id"], "kind": r["kind"], "title": r["title"], "srcIdx": t["idx"]})
        ui = {"tabs": tabs, "active": tabs[-1]["id"] if tabs else None, "rankStates": {}}
        conn.execute(text("UPDATE sessions SET ui_json = :u WHERE id = :i"), {"u": json.dumps(ui), "i": sid})


async def _last_answer(events) -> dict:
    last = None
    async for ev in events:
        if ev["type"] == "error":
            raise RuntimeError(ev)
        last = ev
    return last["answer"]


def _delete(ids: list[str]) -> None:
    with connect() as conn:
        for t in TABLES:
            col = "id" if t == "sessions" else "session_id"
            conn.execute(text(f"DELETE FROM {t} WHERE {col} IN ({','.join(repr(i) for i in ids)})"))
        if query(conn, "SELECT name FROM sqlite_master WHERE name = 'checkpoints'"):
            for t in ("checkpoints", "writes"):
                conn.execute(text(f"DELETE FROM {t} WHERE thread_id IN ({','.join(repr(i) for i in ids)})"))


def export(ids: list[str]) -> None:
    """Rows for the example sessions, plus each one's latest graph checkpoint so follow-ups work."""
    marks = ",".join(repr(i) for i in ids)
    out: dict = {}
    with connect() as conn:
        for t in TABLES:
            col = "id" if t == "sessions" else "session_id"
            out[t] = query(conn, f"SELECT * FROM {t} WHERE {col} IN ({marks}) ORDER BY rowid")
        for o in out["overrides"]:
            o.pop("id")
        latest = query(conn, f"SELECT * FROM checkpoints c WHERE thread_id IN ({marks}) AND checkpoint_id = "
                       "(SELECT MAX(checkpoint_id) FROM checkpoints d WHERE d.thread_id = c.thread_id)")
        out["checkpoints"] = [{**r, "parent_checkpoint_id": None} for r in latest]
        out["writes"] = [w for r in latest for w in query(
            conn, "SELECT * FROM writes WHERE thread_id = :t AND checkpoint_id = :c",
            t=r["thread_id"], c=r["checkpoint_id"])]
    for t in ("checkpoints", "writes"):
        for r in out[t]:
            for k, v in r.items():
                if isinstance(v, bytes):
                    r[k] = {"b64": base64.b64encode(v).decode()}
    OUT.write_bytes(gzip.compress(json.dumps(out, default=str).encode(), mtime=0))
    print(f"wrote {OUT.relative_to(ROOT)}: {len(ids)} sessions, {OUT.stat().st_size // 1024} KB")


# ---------- load ----------
async def _setup_checkpointer() -> None:
    async with AsyncSqliteSaver.from_conn_string(str(get_settings().db_path)) as saver:
        await saver.setup()


def load() -> int:
    if not OUT.exists():
        return 0
    data = json.loads(gzip.decompress(OUT.read_bytes()))
    asyncio.run(_setup_checkpointer())
    ids = [s["id"] for s in data["sessions"]]
    _delete(ids)
    start = dt.datetime.now(dt.UTC).replace(microsecond=0)
    for i, s in enumerate(sorted(data["sessions"], key=lambda s: s["id"])):  # listed in file order
        s["created_at"] = s["updated_at"] = (start - dt.timedelta(minutes=i + 1)).isoformat()
    with connect() as conn:
        for t in (*TABLES, "checkpoints", "writes"):
            for r in data.get(t, []):
                r = {k: base64.b64decode(v["b64"]) if isinstance(v, dict) and "b64" in v else v
                     for k, v in r.items()}
                cols = ", ".join(r)
                conn.execute(text(f"INSERT INTO {t} ({cols}) VALUES ({', '.join(':' + c for c in r)})"), r)
    return len(ids)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "record":
        names = sys.argv[2:]
        # newest last, so the first example sits at the top of the session list
        paths = [SCRIPTS / f"{n}.yaml" for n in names] if names else sorted(SCRIPTS.glob("*.yaml"), reverse=True)
        asyncio.run(_record(paths))
        export(["ex_" + p.stem for p in sorted(SCRIPTS.glob("*.yaml"))])
    elif cmd == "load":
        print(f"{load()} example sessions loaded")
    else:
        print(__doc__)
