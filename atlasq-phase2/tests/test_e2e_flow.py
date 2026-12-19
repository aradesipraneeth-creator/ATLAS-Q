"""End-to-end flow: login -> R1 -> R2 -> R3 export -> RBAC 403 -> admin audit check."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend import db, main


def test_full_e2e_flow():
    main.reset_rate_limiter()
    db.init_db()
    client = TestClient(main.app)

    # 1. Login as analyst
    login = client.post(
        "/api/auth/login",
        json={"username": "analyst_kkd", "password": "Analyst@123"},
    )
    assert login.status_code == 200
    analyst_hdr = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # 2. R1 nowcast & skill
    assert client.post("/api/r1/refresh").status_code == 200
    assert client.get("/api/r1/skill").status_code == 200

    # 3. R2 flood sim
    sim = client.post("/api/r2/simulate", json={"rain_mm": 100})
    assert sim.status_code == 200
    assert sim.json()["runtime_seconds"] < 120.0

    # 4. R3 export (GeoJSON + PDF)
    assert client.get("/api/r3/export/geojson?rain_mm=100", headers=analyst_hdr).status_code == 200
    assert client.get("/api/r3/export/pdf?rain_mm=100", headers=analyst_hdr).status_code == 200

    # 5. RBAC 403 on dispatch for analyst
    assert client.post(
        "/api/r3/dispatch",
        json={"ward_id": "KKD-W1", "rain_mm": 100, "message": "E2E test", "language": "en"},
        headers=analyst_hdr,
    ).status_code == 403

    # 6. Admin checks audit trail
    admin_login = client.post(
        "/api/auth/login",
        json={"username": "admin_kkd", "password": "Admin@123"},
    )
    assert admin_login.status_code == 200
    admin_hdr = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}
    audit = client.get("/api/r4/audit?limit=50", headers=admin_hdr)
    assert audit.status_code == 200
    acts = {e["action"] for e in audit.json()["entries"]}
    assert {"login_success", "export_geojson", "export_pdf", "rbac_denied"}.issubset(acts)
