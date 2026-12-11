"""Anonymous usage events, the admin service metrics, and the health check's model probe."""
from fastapi.testclient import TestClient

from app import agent, llm
from app.db import connect
from app.main import app
from tests.test_platform import login, user_id
from tests.test_providers import FakeProvider


def test_question_events_are_anonymous_and_feed_metrics(monkeypatch):
    with connect() as conn:
        conn.execute("DELETE FROM usage_events")
    member = login("usage-member@x.test")
    uid = user_id("usage-member@x.test")
    monkeypatch.setattr(llm, "providers", lambda: [FakeProvider("local", text="Refunds within 30 days.")])
    done = [e for e in agent.run("What is our SECRET refund policy?", [], user_id=uid, email="usage-member@x.test")][-1]
    assert member.post(f"/api/runs/{done['run_id']}/feedback", json={"value": 1, "note": "great"}).status_code == 200
    with connect() as conn:
        rows = conn.execute("SELECT * FROM usage_events").fetchall()
    assert {r[2] for r in rows} >= {"question", "feedback", "sign_in"}
    dump = str(rows)
    assert "SECRET" not in dump and "Refunds" not in dump and "great" not in dump and "usage-member" not in dump and str(uid) not in [r[3] for r in rows]

    assert member.get("/api/admin/metrics").status_code == 403
    m = login("usage-admin@x.test", "admin").get("/api/admin/metrics").json()
    assert m["questions"] == 1 and m["error_rate"] == 0 and m["latency_p50_ms"] is not None
    assert m["feedback"] == {"up": 1, "down": 0} and m["weekly_users"][-1]["users"] >= 1 and m["by_model"][0]["model"] == "local-model"


def test_health_reports_model_server(monkeypatch):
    monkeypatch.setattr(llm, "LOCAL_URL", "")
    assert TestClient(app).get("/api/health").json()["model"] is None
    monkeypatch.setattr(llm, "LOCAL_URL", "http://127.0.0.1:9/v1")  # nothing listens there
    r = TestClient(app).get("/api/health")
    assert r.status_code == 503 and r.json()["model"]["ok"] is False and r.json()["db"]
