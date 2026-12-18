from pathlib import Path
from fastapi.testclient import TestClient

from backend.main import app
from backend.agentic_routes import init_agentic_models

client = TestClient(app)


def test_health_and_head_root():
    assert client.get("/api/health").status_code == 200
    assert client.head("/").status_code == 200


def test_mission_and_agentic_run():
    m = client.get("/api/mission")
    assert m.status_code == 200
    assert "model_mode" in m.json()
    assert "spoken_brief" in m.json()

    r = client.post(
        "/api/agentic/run",
        json={"prompt": "Kakinada 68 kt 978 hPa 12 hr forecast"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["district"] == "Kakinada"
    assert body["wind_kt"] == 68.0
    assert body["pressure_hpa"] == 978.0
    assert body["lead_hr"] == 12
    assert body["authorization_status"] == "PENDING_OFFICER_AUTHORIZATION"
    assert "Kakinada" in body["spoken_brief"]


def test_authorize_approve_and_abort():
    client.post("/api/agentic/run", json={"prompt": "Visakhapatnam 60 kt 985 hPa 6 hr"})
    ok = client.post("/api/authorize", json={"decision": "APPROVE", "officer_note": "Cleared"})
    assert ok.status_code == 200
    assert ok.json()["authorization_status"] == "AUTHORIZED"

    ab = client.post("/api/authorize", json={"decision": "ABORT", "officer_note": "Hold"})
    assert ab.status_code == 200
    assert ab.json()["authorization_status"] == "ABORTED"


def test_physics_fallback_when_weights_missing():
    state = init_agentic_models(
        cfc_path=Path("outputs/nonexistent/cfc.pt"),
        gat_path=Path("outputs/nonexistent/gat.pt"),
    )
    assert state["model_mode"] == "physics_fallback"
