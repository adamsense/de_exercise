"""Document search tool: passages from FAA and airport documents, for the "why" behind the numbers."""

from pydantic import BaseModel, Field

from backend.data.db import connect
from backend.data.db import query as sql_query
from backend.rag.search import search

from .base import SourceRef, ToolResult


class SearchArgs(BaseModel):
    query: str = Field(description="What to look for, short, e.g. 'SFO runway spacing low visibility'")
    airports: list[str] = Field(default_factory=list, description="IATA codes to limit the search to")
    k: int = Field(5, ge=1, le=10, description="Passages to return")


def search_documents(query: str, airports: list[str] | None = None, k: int = 5) -> ToolResult:
    """Search a small set of FAA and airport documents (capacity profiles, master plans, capacity
    studies) and return passages with document, page and link. Use for the 'why' behind a number:
    runway limits, weather, caps, planned projects. Cite each passage you use; if nothing relevant
    comes back, say the why is not sourced."""
    with connect() as conn:
        if not sql_query(conn, "SELECT 1 FROM sqlite_master WHERE name = 'rag_vec'"):
            return ToolResult.fail("the document index is not built; run make setup")
        hits = search(conn, query, airports, k)
        covered = sql_query(conn, "SELECT id, title, airports FROM rag_docs")
    if not hits:
        return ToolResult(summary=f"no relevant passage for '{query}'", data={"passages": [],
                          "corpus": covered}, assumptions=["The corpus covers a few airports only; "
                          "see corpus for which."])
    srcs = {h["doc_id"]: SourceRef(id=h["doc_id"], publisher=h["publisher"], dataset=h["title"],
                                   as_of=h["published"], url=h["url"]) for h in hits}
    passages = [{"doc_id": h["doc_id"], "title": h["title"], "page": h["page"], "text": h["text"],
                 "url": f"{h['url']}#page={h['page']}", "distance": h["distance"]} for h in hits]
    return ToolResult(summary=f"{len(hits)} passages from " + ", ".join(sorted(srcs)),
                      data={"passages": passages}, sources=list(srcs.values()),
                      assumptions=["Passages are quoted from the documents as published; older "
                                   "documents may not reflect current plans."])
