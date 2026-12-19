"""Document search: passage splitting and airport filtering, with a stub embedding (no model, no network)."""

import struct

from sqlalchemy import text

from backend.data.db import connect
from backend.rag import search as search_mod
from backend.rag.embed import DIM
from backend.rag.index import CHUNK_CHARS, chunks
from backend.tools.documents import search_documents


def test_chunks_overlap_and_skip_noise():
    page = " ".join(f"Sentence number {i} about runway spacing." for i in range(200))
    parts = chunks(page)
    assert len(parts) > 3 and all(len(p) <= CHUNK_CHARS for p in parts)
    assert parts[0][-60:].split(".")[-2] in parts[1]  # consecutive passages overlap
    assert chunks("Page 3") == []


def _vec(i: int) -> list[float]:
    v = [0.0] * DIM
    v[i] = 1.0
    return v


def _seed(conn):
    conn.execute(text(f"CREATE VIRTUAL TABLE rag_vec USING vec0(embedding float[{DIM}] distance_metric=cosine)"))
    docs = [("d_sfo", "SFO"), ("d_all", "*"), ("d_sna", "SNA")]
    for i, (doc, tags) in enumerate(docs):
        conn.execute(text("INSERT INTO rag_docs VALUES (:i, :i, 'FAA', '2019', 'https://x', :a)"), {"i": doc, "a": tags})
        conn.execute(text("INSERT INTO rag_chunks (id, doc_id, page, text) VALUES (:n, :d, 2, :t)"),
                     {"n": i + 1, "d": doc, "t": f"passage from {doc}"})
        conn.execute(text("INSERT INTO rag_vec (rowid, embedding) VALUES (:n, :v)"),
                     {"n": i + 1, "v": struct.pack(f"{DIM}f", *_vec(0 if doc == "d_sna" else i + 1))})


def test_search_filters_by_airport_and_cites_page(monkeypatch):
    with connect() as conn:
        _seed(conn)
    monkeypatch.setattr(search_mod, "embed_query", lambda q: _vec(0))
    r = search_documents("passenger cap", ["SNA"], k=3)
    assert r.ok and r.data["passages"][0]["doc_id"] == "d_sna"
    assert r.data["passages"][0]["url"].endswith("#page=2")
    assert {p["doc_id"] for p in r.data["passages"]} <= {"d_sna", "d_all"}
    assert r.sources and r.sources[0].as_of == "2019"


def test_no_index_is_an_honest_gap():
    r = search_documents("anything")  # the test DB has no vector table
    assert r.ok is False and "make setup" in r.error
