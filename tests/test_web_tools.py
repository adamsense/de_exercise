"""Web, live and override tools: the guards that run before any network call."""

import pytest

from backend.config import get_settings
from backend.tools.live import live_traffic
from backend.tools.web import fetch_url, propose_override, web_search


@pytest.mark.parametrize("url", ["http://localhost:8000/api/health", "http://127.0.0.1/", "file:///etc/passwd",
                                 "http://169.254.169.254/latest/meta-data", "ftp://example.org/x"])
def test_fetch_refuses_local_and_non_http(url):
    r = fetch_url(url)
    assert not r.ok and "public http" in r.error


def test_web_search_off_without_key(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "")
    get_settings.cache_clear()
    r = web_search("SFO passengers 2026")
    assert not r.ok and "TAVILY_API_KEY" in r.error


def test_override_is_a_proposal_marked_web():
    r = propose_override("bos", "pax_growth_since_2019", 0.05, "https://example.org", "Example", "2026-11", "Up 5%.")
    assert r.ok and r.data["proposal"]["iata"] == "BOS"
    assert r.sources[0].kind == "web"


def test_override_rejects_unknown_metric_and_airport():
    assert not propose_override("BOS", "profit", 1, "https://x.org", "x", "x", "x").ok
    assert not propose_override("ZZZ", "load_factor", 0.8, "https://x.org", "x", "x", "x").ok


def test_live_traffic_unknown_airport():
    assert not live_traffic("ZZZ").ok


def test_accepted_override_stays_in_its_session():
    from sqlalchemy import text

    from backend.data.db import connect
    from backend.tools.airports import get_airport_metrics
    from backend.tools.base import current_session

    with connect() as conn:
        conn.execute(text("INSERT INTO overrides (iata, metric, value, source_url, accepted_at, session_id) "
                          "VALUES ('BOS', 'load_factor', 0.99, 'https://x.org', 'now', 's_a')"))
    lf = {}
    for sid in ("s_a", "s_b"):
        tok = current_session.set(sid)
        lf[sid] = get_airport_metrics(["BOS"]).data["airports"][0]["metrics"]["load_factor"]
        current_session.reset(tok)
    assert lf["s_a"] == 0.99 and lf["s_b"] != 0.99
