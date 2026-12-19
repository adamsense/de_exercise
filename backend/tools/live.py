"""Live traffic from OpenSky: aircraft near an airport right now. Labelled live, never scored."""

import datetime as dt

import httpx
from pydantic import BaseModel, Field

from backend.config import get_settings
from backend.data.db import connect, query

from .base import SourceRef, ToolResult

STATES = "https://opensky-network.org/api/states/all"
TOKEN = "https://auth.opensky-network.org/auth/realms/opensky-network/protocol/openid-connect/token"
BOX_DEG = 0.3  # about 30 km around the airport


class LiveArgs(BaseModel):
    code: str = Field(description="IATA code of the airport")


def _token() -> str | None:
    s = get_settings()
    if not (s.opensky_client_id and s.opensky_client_secret):
        return None  # anonymous access works, with a lower daily limit
    r = httpx.post(TOKEN, data={"grant_type": "client_credentials", "client_id": s.opensky_client_id,
                                "client_secret": s.opensky_client_secret}, timeout=15)
    r.raise_for_status()
    return r.json()["access_token"]


def live_traffic(code: str) -> ToolResult:
    """Aircraft on the ground and in the air within about 30 km of an airport right now, from
    OpenSky. Use only when the analyst asks about live or current traffic. A snapshot of one
    moment: never use it for scores or trends."""
    code = code.upper()
    with connect() as conn:
        ap = query(conn, "SELECT name, lat, lon FROM airports WHERE iata = :c", c=code)
    if not ap:
        return ToolResult.fail(f"unknown airport {code}")
    a = ap[0]
    box = {"lamin": a["lat"] - BOX_DEG, "lamax": a["lat"] + BOX_DEG,
           "lomin": a["lon"] - BOX_DEG, "lomax": a["lon"] + BOX_DEG}
    tok = _token()
    r = httpx.get(STATES, params=box, timeout=20, headers={"Authorization": f"Bearer {tok}"} if tok else {})
    if r.status_code == 429:
        return ToolResult.fail("OpenSky rate limit reached; live data is unavailable for now")
    r.raise_for_status()
    body = r.json()
    states = body.get("states") or []
    on_ground = [s for s in states if s[8]]
    low = [s for s in states if not s[8] and (s[7] or s[13] or 99999) < 3000]  # below 3,000 m
    at = dt.datetime.fromtimestamp(body["time"], dt.UTC).strftime("%Y-%m-%d %H:%M UTC")
    data = {"airport": code, "name": a["name"], "at": at, "on_ground": len(on_ground),
            "airborne_low": len(low), "airborne_total": len(states) - len(on_ground),
            "callsigns_on_ground": sorted({(s[1] or "").strip() for s in on_ground} - {""})[:30]}
    src = SourceRef(id="opensky_live", publisher="OpenSky Network", dataset="Live state vectors",
                    as_of=at, url="https://opensky-network.org", kind="live")
    return ToolResult(summary=f"{code} at {at}: {data['on_ground']} aircraft on the ground, "
                      f"{data['airborne_low']} airborne below 3,000 m nearby",
                      data=data, sources=[src],
                      assumptions=["Live snapshot of one moment from volunteer ADS-B receivers; "
                                   "coverage varies and it is not used in any score."])
