"""Dataset loaders: each load() turns a tiny fixture into rows plus a `sources` entry.

Add one test here per new source (see the add-data-source skill).
"""

from backend.data.db import connect, query
from backend.data.sources import SOURCES, ourairports

AIRPORTS_CSV = """id,ident,type,name,latitude_deg,longitude_deg,iso_country,iso_region,municipality,iata_code,local_code
1,KBOS,large_airport,Boston Logan,42.36,-71.0,US,US-MA,Boston,BOS,BOS
2,KXYZ,heliport,A heliport,40.0,-70.0,US,US-MA,Town,XYZ,XYZ
3,CYYZ,large_airport,Toronto Pearson,43.6,-79.6,CA,CA-ON,Toronto,YYZ,
4,KANC,large_airport,Anchorage,61.17,-150.0,US,US-AK,Anchorage,anc,
"""


def test_ourairports_keeps_us_airports_with_iata(tmp_path):
    path = tmp_path / "airports.csv"
    path.write_text(AIRPORTS_CSV)
    with connect() as conn:
        n = ourairports.load(conn, path)
        rows = {r["iata"]: r for r in query(conn, "SELECT * FROM airports")}
        src = query(conn, "SELECT * FROM sources WHERE id = 'ourairports'")
    assert n == 2 and set(rows) == {"BOS", "ANC"}  # no heliport, no Canada
    assert rows["ANC"]["faa_lid"] == "ANC"  # missing local code falls back to IATA, upper case
    assert src and src[0]["as_of"]


def test_every_source_declares_where_and_when():
    for mod in SOURCES:
        s = mod.SOURCE
        assert s.id and s.publisher and s.url.startswith("http") and s.as_of, s.id
        assert callable(mod.fetch) and callable(mod.load)
