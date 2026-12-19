"""Vector search over the document passages, optionally limited to some airports."""

import struct

from sqlalchemy import Connection

from backend.data.db import query

from .embed import DIM, embed_query


def search(conn: Connection, question: str, airports: list[str] | None = None, k: int = 5,
           max_distance: float = 0.6) -> list[dict]:
    """Closest passages first. A document tagged "*" covers many airports, so it always qualifies."""
    v = struct.pack(f"{DIM}f", *embed_query(question))
    hits = query(conn, "SELECT rowid AS id, distance FROM rag_vec WHERE embedding MATCH :v AND k = :k "
                 "ORDER BY distance", v=v, k=max(50, k * 10))
    if not hits:
        return []
    ids = ",".join(str(h["id"]) for h in hits)
    rows = {r["id"]: r for r in query(
        conn, "SELECT c.id, c.page, c.text, d.id AS doc_id, d.title, d.publisher, d.published, d.url, "
        f"d.airports FROM rag_chunks c JOIN rag_docs d ON d.id = c.doc_id WHERE c.id IN ({ids})")}
    want = {a.upper() for a in airports or []}
    out = []
    for h in hits:
        r = rows[h["id"]]
        tags = set(r["airports"].split())
        if h["distance"] > max_distance or (want and not (want & tags or "*" in tags)):
            continue
        out.append({**r, "distance": round(h["distance"], 3)})
        if len(out) == k:
            break
    return out
