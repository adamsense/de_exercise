from fastapi.testclient import TestClient

from backend.api.main import app
from backend.tools.airports import rank_airports


def test_sessions_and_rescore_without_model():
    with TestClient(app) as c:
        assert c.get("/api/health").json()["status"] == "ok"
        sid = c.post("/api/sessions").json()["id"]
        assert c.get(f"/api/sessions/{sid}").json()["turns"] == []
        rs = rank_airports(region="New England").result_set_id
        base = c.get(f"/api/results/{rs}").json()["data"]["rows"]
        out = c.post(f"/api/results/{rs}/rescore", json={"exclude": [base[0]["iata"]]}).json()
        assert base[0]["iata"] not in [r["iata"] for r in out["data"]["rows"]]
        heavy = c.post(f"/api/results/{rs}/rescore", json={"weights": {
            "demand_growth": 100, "capacity_pressure": 0, "revenue_quality": 0, "feasibility": 0}}).json()
        assert heavy["data"]["weights"]["demand_growth"] == 100
        assert c.put(f"/api/sessions/{sid}/ui", json={"tabs": []}).json()["ok"]


def test_chat_rejects_empty_and_unknown_session():
    with TestClient(app) as c:
        assert c.post("/api/sessions/nope/chat", json={"question": "hi"}).status_code == 404
        sid = c.post("/api/sessions").json()["id"]
        assert c.post(f"/api/sessions/{sid}/chat", json={"question": "  "}).status_code == 400
