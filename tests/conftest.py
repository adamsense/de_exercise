"""A tiny hand-made database, so tool tests are fast, offline and exact."""

import pytest
from sqlalchemy import text

from backend.config import get_settings
from backend.data import db

AIRPORTS = [  # iata, name, state, hub, enp 2019, enp 2025
    ("BOS", "Boston Logan", "MA", "L", 20_000_000, 21_000_000),
    ("BDL", "Bradley", "CT", "M", 3_000_000, 3_300_000),
    ("PWM", "Portland Jetport", "ME", "S", 1_000_000, 1_200_000),
    ("LAX", "Los Angeles Intl", "CA", "L", 42_000_000, 38_000_000),
    ("SNA", "John Wayne", "CA", "M", 5_000_000, 5_600_000),
    ("ANC", "Anchorage", "AK", "M", 2_700_000, 2_800_000),
]
ROUTES = [  # origin, dest, country, carrier, departures, seats, passengers, miles
    ("BOS", "LHR", "GB", "BA", 700, 200_000, 170_000, 3260),
    ("BOS", "LAX", "US", "AA", 1500, 250_000, 220_000, 2611),
    ("BOS", "DCA", "US", "AA", 3000, 300_000, 255_000, 399),
    ("BDL", "ORD", "US", "UA", 1000, 120_000, 100_000, 783),
    ("PWM", "JFK", "US", "B6", 900, 90_000, 80_000, 273),
    ("LAX", "SFO", "US", "UA", 5000, 700_000, 560_000, 337),
    ("SNA", "DEN", "US", "UA", 2000, 300_000, 270_000, 846),
    ("ANC", "SEA", "US", "AS", 3000, 450_000, 380_000, 1448),
    ("ANC", "ATL", "US", "DL", 100, 20_000, 18_000, 3417),
    ("ANC", "FAI", "US", "AS", 1900, 140_000, 100_000, 261),
]


@pytest.fixture(autouse=True)
def test_db(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    get_settings.cache_clear()
    db.get_engine.cache_clear()
    with db.connect() as conn:
        db.create_schema(conn)
        for sid in ["ourairports", "faa_enplanements", "bts_t100", "bts_ontime", "faa_aip_grants", "bts_db1b"]:
            conn.execute(text("INSERT INTO sources VALUES (:i, 'Test', :i, 'http://x', '2025', '2026-12-19', '')"),
                         {"i": sid})
        for iata, name, st, hub, e19, e25 in AIRPORTS:
            conn.execute(text("INSERT INTO airports VALUES (:i, :i, :n, :n, :s, 40, -70, 'large_airport')"),
                         {"i": iata, "n": name, "s": st})
            conn.execute(text("INSERT INTO enplanements VALUES (:i, 2019, :e, :h), (:i, 2025, :f, :h)"),
                         {"i": iata, "e": e19, "f": e25, "h": hub})
            conn.execute(text("INSERT INTO ontime VALUES (:i, 2025, 1000, :d, 15, 0.01)"),
                         {"i": iata, "d": 0.3 if iata == "LAX" else 0.2})
            conn.execute(text("INSERT INTO aip_grants VALUES (:i, 2025, 10000000, 2)"), {"i": iata})
        for r in ROUTES:
            conn.execute(text("INSERT INTO route_segments VALUES (2025, :o, :d, :c, :k, :k, :n, :s, :p, :m)"),
                         dict(zip("odcknspm", r)))
    yield
    get_settings.cache_clear()
    db.get_engine.cache_clear()
