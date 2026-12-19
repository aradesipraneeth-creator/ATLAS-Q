"""Tests for Auth, RBAC (403), Pydantic validation (422), rate limit (429), secret redaction, and audit_log."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend import config, db, main


def _login(client: TestClient, username: str, password: str):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def test_health_and_frontend_root():
    main.reset_rate_limiter()
    db.init_db()
    client = TestClient(main.app)
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert client.head("/").status_code == 200
    assert "ATLAS-Q Phase-2" in client.get("/").text


def test_auth_secret_redaction_and_invalid_login():
    main.reset_rate_limiter()
    db.init_db()
    client = TestClient(main.app)

    bad = _login(client, "analyst_kkd", "WrongPass!")
    assert bad.status_code == 401

    ok = _login(client, "analyst_kkd", "Analyst@123")
    assert ok.status_code == 200
    body = ok.json()
    assert "access_token" in body
    assert "password_hash" not in body["user"]
    assert "password" not in body["user"]

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200
    assert me.json()["role"] == "analyst"


def test_rbac_403_and_admin_audit():
    main.reset_rate_limiter()
    db.init_db()
    client = TestClient(main.app)

    analyst_tok = _login(client, "analyst_kkd", "Analyst@123").json()["access_token"]
    officer_tok = _login(client, "officer_kkd", "Officer@123").json()["access_token"]
    admin_tok = _login(client, "admin_kkd", "Admin@123").json()["access_token"]

    # Analyst cannot dispatch or view audit
    assert client.post(
        "/api/r3/dispatch",
        json={"ward_id": "KKD-W1", "rain_mm": 100, "message": "Test alert", "language": "en"},
        headers={"Authorization": f"Bearer {analyst_tok}"},
    ).status_code == 403
    assert client.get(
        "/api/r4/audit",
        headers={"Authorization": f"Bearer {analyst_tok}"},
    ).status_code == 403

    # Officer can dispatch, cannot view audit
    dsp = client.post(
        "/api/r3/dispatch",
        json={"ward_id": "KKD-W2", "rain_mm": 150, "message": "Move to shelter", "language": "te"},
        headers={"Authorization": f"Bearer {officer_tok}"},
    )
    assert dsp.status_code == 200
    assert "receipt_id" in dsp.json()
    assert client.get(
        "/api/r4/audit",
        headers={"Authorization": f"Bearer {officer_tok}"},
    ).status_code == 403

    # Admin can view audit log and it records 403s and dispatches
    aud = client.get("/api/r4/audit?limit=50", headers={"Authorization": f"Bearer {admin_tok}"})
    assert aud.status_code == 200
    actions = {e["action"] for e in aud.json()["entries"]}
    assert "rbac_denied" in actions
    assert "dispatch_alert" in actions


def test_pydantic_422_and_subscriptions():
    main.reset_rate_limiter()
    db.init_db()
    client = TestClient(main.app)

    assert client.post("/api/r2/simulate", json={"rain_mm": 9999}).status_code == 422
    assert client.post("/api/r2/simulate", json={"rain_mm": -5}).status_code == 422

    tok = _login(client, "analyst_kkd", "Analyst@123").json()["access_token"]
    sub = client.post(
        "/api/r3/subscriptions",
        json={"ward_id": "KKD-W1", "channel": "in_app", "language": "hi", "threshold_mm": 120, "active": True},
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert sub.status_code == 200
    lst = client.get("/api/r3/subscriptions", headers={"Authorization": f"Bearer {tok}"})
    assert lst.status_code == 200
    assert len(lst.json()["subscriptions"]) >= 1


def test_rate_limit_429_with_retry_after():
    main.reset_rate_limiter()
    orig_limit = config.RATE_LIMIT_PER_MIN
    config.RATE_LIMIT_PER_MIN = 3
    try:
        client = TestClient(main.app)
        codes = [client.get("/api/r1/skill").status_code for _ in range(5)]
        assert 429 in codes
        resp_429 = client.get("/api/r1/skill")
        assert resp_429.status_code == 429
        assert "retry-after" in {k.lower() for k in resp_429.headers.keys()}
    finally:
        config.RATE_LIMIT_PER_MIN = orig_limit
        main.reset_rate_limiter()
