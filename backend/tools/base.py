"""What every tool returns, and the helpers tools share.

A tool never returns a bare number: data always travels with its sources and their dates, and
each value's kind (official, derived, web) is set here in code, never by the model.
"""

import datetime as dt
import json
import uuid
from contextvars import ContextVar
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import Connection, text

from backend.data.db import connect, query

Kind = Literal["official", "derived", "web", "live"]

# Set by the API per request, so tools can save result sets under the right session.
current_session: ContextVar[str | None] = ContextVar("current_session", default=None)


class SourceRef(BaseModel):
    id: str
    publisher: str
    dataset: str
    as_of: str
    url: str
    kind: Kind = "official"


class ToolResult(BaseModel):
    ok: bool = True
    summary: str = ""  # one line for the model; the UI gets `data`
    data: Any = None
    sources: list[SourceRef] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    result_set_id: str | None = None
    error: str | None = None

    @classmethod
    def fail(cls, message: str) -> ToolResult:
        return cls(ok=False, error=message, summary=f"couldn't complete: {message}")

    def for_model(self, max_chars: int = 6000) -> str:
        """Compact JSON the model reads. Large data is cut; the full result stays in the result set."""
        body = self.model_dump(exclude_none=True)
        s = json.dumps(body, default=str)
        if len(s) > max_chars:
            body["data"] = "(truncated; full data saved in the result set)"
            body["data_preview"] = json.dumps(self.data, default=str)[: max_chars // 2]
            s = json.dumps(body, default=str)
        return s


def sources(conn: Connection, ids: list[str]) -> list[SourceRef]:
    rows = query(conn, "SELECT * FROM sources")
    by = {r["id"]: r for r in rows}
    return [SourceRef(id=i, publisher=by[i]["publisher"], dataset=by[i]["dataset"],
                      as_of=by[i]["as_of"], url=by[i]["url"]) for i in ids if i in by]


def save_result_set(kind: str, title: str, params: dict, data: Any, srcs: list[SourceRef]) -> str:
    rs_id = "rs_" + uuid.uuid4().hex[:8]
    with connect() as conn:
        conn.execute(
            text("INSERT INTO result_sets (id, session_id, kind, title, params_json, data_json, "
                 "sources_json, created_at) VALUES (:id, :sid, :kind, :title, :p, :d, :s, :t)"),
            {"id": rs_id, "sid": current_session.get(), "kind": kind, "title": title,
             "p": json.dumps(params), "d": json.dumps(data, default=str),
             "s": json.dumps([x.model_dump() for x in srcs]),
             "t": dt.datetime.now(dt.UTC).isoformat(timespec="seconds")},
        )
    return rs_id


def load_result_set(rs_id: str) -> dict | None:
    with connect() as conn:
        rows = query(conn, "SELECT * FROM result_sets WHERE id = :id", id=rs_id)
    if not rows:
        return None
    r = rows[0]
    return {"id": r["id"], "kind": r["kind"], "title": r["title"], "session_id": r["session_id"],
            "params": json.loads(r["params_json"]), "data": json.loads(r["data_json"]),
            "sources": json.loads(r["sources_json"]), "created_at": r["created_at"]}
