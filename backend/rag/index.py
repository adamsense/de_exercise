"""Build the document index.

`python -m backend.rag.index` downloads the PDFs, splits them into passages and stores the text
(run when the corpus changes, then `make snapshot`). `build_vectors()` embeds the stored text
locally; load_snapshot calls it, so a fresh clone needs no PDF downloads.
"""

import logging
import re
import struct
from pathlib import Path

from pypdf import PdfReader
from sqlalchemy import Connection, text

from backend.data.db import connect, create_schema, query
from backend.data.sources.base import download

from .corpus import DOCS
from .embed import DIM, embed

logging.getLogger("pypdf").setLevel(logging.ERROR)  # font warnings, not errors
RAW = Path(__file__).resolve().parent.parent / "data" / "raw" / "docs"
CHUNK_CHARS = 1200
OVERLAP = 200


def chunks(page_text: str) -> list[str]:
    """Split a page into overlapping passages on sentence ends where possible."""
    t = re.sub(r"\s+", " ", page_text).strip()
    out, i = [], 0
    while i < len(t):
        end = min(i + CHUNK_CHARS, len(t))
        if end < len(t):
            cut = t.rfind(". ", i + CHUNK_CHARS // 2, end)
            end = cut + 1 if cut > 0 else end
        piece = t[i:end].strip()
        if len(piece) > 80:  # skip headers, page numbers and blank pages
            out.append(piece)
        if end >= len(t):
            break
        i = max(end - OVERLAP, i + 1)
    return out


def ingest(conn: Connection) -> int:
    conn.execute(text("DELETE FROM rag_chunks"))
    conn.execute(text("DELETE FROM rag_docs"))
    n = 0
    for d in DOCS:
        path = download(d.url, RAW / f"{d.id}.pdf")
        conn.execute(text("INSERT INTO rag_docs VALUES (:id, :title, :publisher, :published, :url, :airports)"),
                     d.__dict__)
        for page_no, page in enumerate(PdfReader(path).pages, 1):
            for c in chunks(page.extract_text() or ""):
                conn.execute(text("INSERT INTO rag_chunks (doc_id, page, text) VALUES (:d, :p, :t)"),
                             {"d": d.id, "p": page_no, "t": c})
                n += 1
        print(f"{d.id}: {n} passages so far", flush=True)
    return n


def build_vectors(conn: Connection, batch: int = 64) -> int:
    conn.execute(text("DROP TABLE IF EXISTS rag_vec"))
    conn.execute(text(f"CREATE VIRTUAL TABLE rag_vec USING vec0(embedding float[{DIM}] distance_metric=cosine)"))
    rows = query(conn, "SELECT id, text FROM rag_chunks ORDER BY id")
    for i in range(0, len(rows), batch):
        part = rows[i:i + batch]
        for r, v in zip(part, embed([r["text"] for r in part]), strict=True):
            conn.execute(text("INSERT INTO rag_vec (rowid, embedding) VALUES (:id, :v)"),
                         {"id": r["id"], "v": struct.pack(f"{DIM}f", *v)})
    return len(rows)


def main() -> None:
    with connect() as conn:
        create_schema(conn)
        print(f"{ingest(conn)} passages stored")
        print(f"{build_vectors(conn)} passages embedded")


if __name__ == "__main__":
    main()
