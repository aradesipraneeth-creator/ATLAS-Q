"""Tests for R1 skill scores & latency, R2 IoU & runtime, R3 50/100/150mm, GeoJSON & PDF."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from backend import db, main


def _token(client: TestClient) -> str:
    return client.post(
        "/api/auth/login",
        json={"username": "analyst_kkd", "password": "Analyst@123"},
    ).json()["access_token"]


def test_r1_nowcast_and_skill():
    main.reset_rate_limiter()
    db.init_db()
    client = TestClient(main.app)

    nc = client.get("/api/r1/nowcast")
    assert nc.status_code == 200
    data = nc.json()
    assert data["region"] == "Kakinada"
    assert len(data["cells"]) == 16
    assert data["model_latency_ms"] < 5000.0
    assert data["source"] in ("live", "fallback")

    sk = client.get("/api/r1/skill")
    assert sk.status_code == 200
    m = sk.json()["metrics"]
    for key in ("pod", "far", "csi"):
        assert 0.0 <= m[key] <= 1.0
    assert "tp" in m["confusion_matrix"]


def test_r2_flood_iou_qubo_and_runtime():
    main.reset_rate_limiter()
    client = TestClient(main.app)

    r = client.post("/api/r2/simulate", json={"rain_mm": 150.0})
    assert r.status_code == 200
    body = r.json()
    assert body["runtime_seconds"] < 120.0
    assert 0.0 <= body["iou_vs_past_event"] <= 1.0
    assert body["flooded_area_km2"] >= 0.0
    assert body["max_depth_m"] > 0.0
    assert "classical_greedy" in body["comparison"]
    assert "qubo_sa" in body["comparison"]


def test_r3_scenarios_geojson_and_pdf():
    main.reset_rate_limiter()
    db.init_db()
    client = TestClient(main.app)
    tok = _token(client)
    hdrs = {"Authorization": f"Bearer {tok}"}

    sc = client.get("/api/r3/scenarios")
    assert sc.status_code == 200
    wards = sc.json()["wards"]
    assert len(wards) == 6
    for w in wards:
        assert set(w["scenarios"].keys()) == {"50", "100", "150"}

    gj = client.get("/api/r3/export/geojson?rain_mm=100", headers=hdrs)
    assert gj.status_code == 200
    parsed = json.loads(gj.text)
    assert parsed["type"] == "FeatureCollection"
    assert len(parsed["features"]) == 6

    pdf = client.get("/api/r3/export/pdf?rain_mm=150", headers=hdrs)
    assert pdf.status_code == 200
    assert pdf.content[:4] == b"%PDF"
    assert len(pdf.content) > 1500
