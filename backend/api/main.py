"""FastAPI app: sessions, a streaming chat endpoint and result sets. No auth: one local user."""

import datetime as dt
import json
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from sqlalchemy import text
from sse_starlette.sse import EventSourceResponse

from backend.config import get_settings
from backend.data.db import connect, create_schema, query
from backend.graph.llm import config_problem, model_name
from backend.graph.runner import open_graph, stream_resume, stream_turn
from backend.tools.airports import rank_airports
from backend.tools.base import current_session, load_result_set


def now() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds")


@asynccontextmanager
async def lifespan(app: FastAPI):
    with connect() as conn:
        create_schema(conn)
    if problem := config_problem():  # the examples still open; questions need a working model
        print(f"\n*** Model settings: {problem}\n", flush=True)
    async with open_graph() as graph:
        app.state.graph = graph
        yield


app = FastAPI(title="Airport investment agent", lifespan=lifespan)


@app.get("/api/health")
def health() -> dict:
    s = get_settings()
    with connect() as conn:
        src = query(conn, "SELECT id, as_of FROM sources ORDER BY id")
    return {"status": "ok", "llm_provider": s.llm_provider, "llm_model": model_name(),
            "model_problem": config_problem(), "sources": src}


# ---------- sessions ----------
class NewSession(BaseModel):
    title: str | None = None


@app.post("/api/sessions")
def create_session(body: NewSession | None = None) -> dict:
    sid = "s_" + uuid.uuid4().hex[:10]
    with connect() as conn:
        conn.execute(text("INSERT INTO sessions (id, title, created_at, updated_at) VALUES (:i, :t, :n, :n)"),
                     {"i": sid, "t": (body and body.title) or "New chat", "n": now()})
    return {"id": sid, "title": "New chat"}


@app.get("/api/sessions")
def list_sessions() -> list[dict]:
    with connect() as conn:
        return query(conn, "SELECT id, title, updated_at FROM sessions s WHERE EXISTS "
                     "(SELECT 1 FROM turns t WHERE t.session_id = s.id) ORDER BY updated_at DESC LIMIT 50")


@app.get("/api/sessions/{sid}")
def get_session(sid: str) -> dict:
    with connect() as conn:
        s = query(conn, "SELECT * FROM sessions WHERE id = :i", i=sid)
        if not s:
            raise HTTPException(404, "no such session")
        turns = query(conn, "SELECT idx, question, answer_json FROM turns WHERE session_id = :i ORDER BY idx", i=sid)
    return {"id": sid, "title": s[0]["title"], "ui": json.loads(s[0]["ui_json"] or "null"),
            "turns": [{"idx": t["idx"], "question": t["question"], "answer": json.loads(t["answer_json"])}
                      for t in turns]}


@app.put("/api/sessions/{sid}/ui")
def save_ui(sid: str, ui: dict) -> dict:
    with connect() as conn:
        conn.execute(text("UPDATE sessions SET ui_json = :u WHERE id = :i"), {"u": json.dumps(ui), "i": sid})
    return {"ok": True}


# ---------- chat ----------
class Ask(BaseModel):
    question: str


@app.post("/api/sessions/{sid}/chat")
async def chat(sid: str, body: Ask):
    q = body.question.strip()[:2000]
    if not q:
        raise HTTPException(400, "empty question")
    with connect() as conn:
        s = query(conn, "SELECT title FROM sessions WHERE id = :i", i=sid)
        if not s:
            raise HTTPException(404, "no such session")
        idx = query(conn, "SELECT COUNT(*) AS n FROM turns WHERE session_id = :i", i=sid)[0]["n"]

    async def events():
        async for ev in stream_turn(app.state.graph, sid, q):
            if ev["type"] == "answer":
                with connect() as conn:
                    conn.execute(text("INSERT INTO turns VALUES (:s, :i, :q, :a, :n)"),
                                 {"s": sid, "i": idx, "q": q, "a": json.dumps(ev["answer"], default=str), "n": now()})
                    title = s[0]["title"] if s[0]["title"] != "New chat" else (q[:48] + ("…" if len(q) > 48 else ""))
                    conn.execute(text("UPDATE sessions SET updated_at = :n, title = :t WHERE id = :i"),
                                 {"n": now(), "t": title, "i": sid})
                ev["title"] = title
                ev["idx"] = idx
            yield {"event": ev["type"], "data": json.dumps(ev, default=str)}

    return EventSourceResponse(events())



class Decision(BaseModel):
    accept: list[str] = []  # proposal ids the analyst accepted; the rest are declined


@app.post("/api/sessions/{sid}/resume")
async def resume(sid: str, body: Decision):
    """The analyst's answer to a paused turn. Replaces that turn's answer with the final one."""
    with connect() as conn:
        last = query(conn, "SELECT idx FROM turns WHERE session_id = :i ORDER BY idx DESC LIMIT 1", i=sid)
    if not last:
        raise HTTPException(404, "nothing to resume")

    async def events():
        async for ev in stream_resume(app.state.graph, sid, body.model_dump()):
            if ev["type"] == "answer":
                with connect() as conn:
                    conn.execute(text("UPDATE turns SET answer_json = :a WHERE session_id = :s AND idx = :i"),
                                 {"a": json.dumps(ev["answer"], default=str), "s": sid, "i": last[0]["idx"]})
                ev["idx"] = last[0]["idx"]
            yield {"event": ev["type"], "data": json.dumps(ev, default=str)}

    return EventSourceResponse(events())

# ---------- result sets ----------
@app.get("/api/results/{rs_id}")
def get_result(rs_id: str) -> dict:
    rs = load_result_set(rs_id)
    if not rs:
        raise HTTPException(404, "no such result set")
    return rs


class Rescore(BaseModel):
    weights: dict[str, float] | None = None
    exclude: list[str] | None = None
    include_overrides: bool = True


@app.post("/api/results/{rs_id}/rescore")
def rescore(rs_id: str, body: Rescore) -> dict:
    """Re-rank a ranking in code with new weights or exclusions. No model call."""
    rs = load_result_set(rs_id)
    if not rs or rs["kind"] != "ranking":
        raise HTTPException(400, "not a ranking")
    p = rs["params"]
    token = current_session.set(rs.get("session_id"))  # that session's accepted overrides apply
    res = rank_airports(region=p.get("region"), states=p.get("states"), codes=p.get("codes"),
                        weights=body.weights or p["weights"],
                        exclude=body.exclude if body.exclude is not None else p.get("exclude"),
                        hub_sizes=p.get("hub_sizes"), top_n=p.get("top_n", 15),
                        include_overrides=body.include_overrides, save=False)
    current_session.reset(token)
    if not res.ok:
        raise HTTPException(400, res.error)
    return {"data": res.data, "sources": [s.model_dump() for s in res.sources]}
