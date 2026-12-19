"""ATLAS-Q Phase-2 FastAPI Application (Render-ready single service)."""

from __future__ import annotations

import json
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from typing import Any, Deque, Dict, Optional

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend import auth, config, db, r1_nowcast, r2_flood, r3_alerts

# Sliding-window per-IP rate limiter state
_RATE_BUCKETS: Dict[str, Deque[float]] = defaultdict(deque)


def reset_rate_limiter() -> None:
    """Clear in-memory rate-limit windows (used by automated tests)."""
    _RATE_BUCKETS.clear()


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    r1_nowcast.get_model_bundle()
    yield


app = FastAPI(
    title=config.APP_NAME,
    description=f"HackWithAditya 2026 — {config.TEAM_NAME} ({config.TEAM_ID}) Kakinada Multi-Hazard Platform",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def sliding_window_rate_limit(request: Request, call_next):
    path = request.url.path
    # Skip static assets and health check from strict API rate limiting
    if path.startswith("/api/"):
        ip = auth.get_client_ip(request)
        now = time.monotonic()
        window = 60.0
        limit = max(1, config.RATE_LIMIT_PER_MIN)
        bucket = _RATE_BUCKETS[ip]
        while bucket and (now - bucket[0]) > window:
            bucket.popleft()
        if len(bucket) >= limit:
            retry_after = max(1, int(window - (now - bucket[0])))
            db.log_audit(
                action="rate_limited",
                resource=path,
                status_code=429,
                client_ip=ip,
                detail=f"Exceeded {limit}/min",
            )
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Please retry shortly."},
                headers={"Retry-After": str(retry_after)},
            )
        bucket.append(now)

    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    return response


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={"detail": "Invalid request parameters", "errors": exc.errors()},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    safe_msg = config.redact_secrets(str(exc))
    db.log_audit(
        action="server_error",
        resource=str(request.url.path),
        status_code=500,
        client_ip=auth.get_client_ip(request),
        detail=safe_msg[:200],
    )
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


# ---------- Pydantic Schemas ----------
class LoginRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=64)
    password: str = Field(..., min_length=4, max_length=128)


class FloodSimulateRequest(BaseModel):
    rain_mm: float = Field(..., ge=0.0, le=500.0)


class DispatchRequest(BaseModel):
    ward_id: str = Field(..., min_length=2, max_length=24)
    rain_mm: float = Field(..., ge=0.0, le=500.0)
    message: str = Field(..., min_length=3, max_length=400)
    language: str = Field("en", pattern="^(en|te|hi)$")


class SubscriptionRequest(BaseModel):
    ward_id: str = Field(..., min_length=2, max_length=24)
    channel: str = Field("in_app", pattern="^(in_app|telegram|sms_sandbox)$")
    language: str = Field("en", pattern="^(en|te|hi)$")
    threshold_mm: float = Field(100.0, ge=25.0, le=500.0)
    active: bool = True


# ---------- Health & Probes ----------
@app.head("/", include_in_schema=False)
def head_root():
    return Response(status_code=200)


@app.get("/health", tags=["Health"])
@app.get("/api/health", tags=["Health"])
def health():
    return {
        "status": "ok",
        "service": config.APP_NAME,
        "team": config.TEAM_ID,
        "region": "Kakinada",
        "coordinates": {"lat": config.KAKINADA_LAT, "lon": config.KAKINADA_LON},
        "model_loaded": r1_nowcast.MODEL_PATH.exists(),
    }


# ---------- Auth (R4) ----------
@app.post("/api/auth/login", tags=["Auth"])
def login(payload: LoginRequest, request: Request):
    ip = auth.get_client_ip(request)
    user = db.get_user_by_username(payload.username)
    if not user or not db.verify_password(payload.password, user["password_hash"]):
        db.log_audit(
            action="login_failed",
            resource="/api/auth/login",
            status_code=401,
            actor=payload.username,
            client_ip=ip,
            detail="Invalid credentials",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )

    token = auth.create_session_token(user["username"], user["role"], user["display_name"])
    db.log_audit(
        action="login_success",
        resource="/api/auth/login",
        status_code=200,
        actor=user["username"],
        role=user["role"],
        client_ip=ip,
        detail="Issued session token",
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": db.sanitize_user(user),
    }


@app.get("/api/auth/me", tags=["Auth"])
def me(user: Dict[str, Any] = Depends(auth.get_current_user)):
    return {
        "username": user["sub"],
        "role": user["role"],
        "display_name": user["name"],
    }


# ---------- R1: Thunderstorm & Lightning Nowcast ----------
@app.get("/api/r1/nowcast", tags=["R1 Nowcast"])
def get_r1_nowcast():
    return r1_nowcast.get_nowcast(force_refresh=False)


@app.post("/api/r1/refresh", tags=["R1 Nowcast"])
def refresh_r1_nowcast():
    return r1_nowcast.get_nowcast(force_refresh=True)


@app.get("/api/r1/skill", tags=["R1 Nowcast"])
def get_r1_skill():
    return r1_nowcast.get_skill_metrics()


# ---------- R2: Fast CPU Flood Simulation & QUBO ----------
@app.post("/api/r2/simulate", tags=["R2 Flood"])
def simulate_r2(payload: FloodSimulateRequest):
    return r2_flood.simulate_flood(payload.rain_mm)


# ---------- R3: Impact-Based Alerts & Exports ----------
@app.get("/api/r3/scenarios", tags=["R3 Alerts"])
def get_r3_scenarios():
    return r3_alerts.get_scenarios()


@app.get("/api/r3/export/geojson", tags=["R3 Alerts"])
def export_r3_geojson(
    request: Request,
    rain_mm: float = Query(100.0, ge=0.0, le=500.0),
    user: Dict[str, Any] = Depends(auth.require_roles("analyst", "district_officer", "admin")),
):
    geojson = r3_alerts.build_geojson(rain_mm)
    db.log_audit(
        action="export_geojson",
        resource="/api/r3/export/geojson",
        status_code=200,
        actor=user["sub"],
        role=user["role"],
        client_ip=auth.get_client_ip(request),
        detail=f"rain_mm={rain_mm}",
    )
    return Response(
        content=json.dumps(geojson),
        media_type="application/geo+json",
        headers={"Content-Disposition": f"attachment; filename=atlasq_kakinada_{int(rain_mm)}mm.geojson"},
    )


@app.get("/api/r3/export/pdf", tags=["R3 Alerts"])
def export_r3_pdf(
    request: Request,
    rain_mm: float = Query(100.0, ge=0.0, le=500.0),
    user: Dict[str, Any] = Depends(auth.require_roles("analyst", "district_officer", "admin")),
):
    pdf_bytes = r3_alerts.build_pdf_bulletin(rain_mm)
    db.log_audit(
        action="export_pdf",
        resource="/api/r3/export/pdf",
        status_code=200,
        actor=user["sub"],
        role=user["role"],
        client_ip=auth.get_client_ip(request),
        detail=f"rain_mm={rain_mm}",
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=atlasq_kakinada_{int(rain_mm)}mm.pdf"},
    )


@app.post("/api/r3/dispatch", tags=["R3 Alerts"])
def dispatch_r3_alert(
    payload: DispatchRequest,
    request: Request,
    user: Dict[str, Any] = Depends(auth.require_roles("district_officer", "admin")),
):
    receipt = r3_alerts.dispatch_alert(
        ward_id=payload.ward_id,
        rain_mm=payload.rain_mm,
        message=payload.message,
        language=payload.language,
        actor=user["sub"],
    )
    db.log_audit(
        action="dispatch_alert",
        resource="/api/r3/dispatch",
        status_code=200,
        actor=user["sub"],
        role=user["role"],
        client_ip=auth.get_client_ip(request),
        detail=f"ward={payload.ward_id} rain={payload.rain_mm} mode={receipt['mode']}",
    )
    return receipt


@app.get("/api/r3/subscriptions", tags=["R3 Alerts"])
def get_subscriptions(user: Dict[str, Any] = Depends(auth.require_roles("analyst", "district_officer", "admin"))):
    username = None if user["role"] == "admin" else user["sub"]
    return {"subscriptions": db.list_subscriptions(username=username)}


@app.post("/api/r3/subscriptions", tags=["R3 Alerts"])
def save_subscription(
    payload: SubscriptionRequest,
    request: Request,
    user: Dict[str, Any] = Depends(auth.require_roles("analyst", "district_officer", "admin")),
):
    record = db.upsert_subscription(
        username=user["sub"],
        ward_id=payload.ward_id,
        channel=payload.channel,
        language=payload.language,
        threshold_mm=payload.threshold_mm,
        active=payload.active,
    )
    db.log_audit(
        action="subscription_updated",
        resource="/api/r3/subscriptions",
        status_code=200,
        actor=user["sub"],
        role=user["role"],
        client_ip=auth.get_client_ip(request),
        detail=f"ward={payload.ward_id} channel={payload.channel} threshold={payload.threshold_mm}",
    )
    return record


# ---------- R4: Admin Audit Log ----------
@app.get("/api/r4/audit", tags=["R4 Audit"])
def get_audit_log(
    limit: int = Query(100, ge=1, le=500),
    user: Dict[str, Any] = Depends(auth.require_roles("admin")),
):
    return {"entries": db.fetch_audit_logs(limit=limit)}


# ---------- Static Frontend Mount ----------
if config.FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(config.FRONTEND_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    def serve_index():
        return FileResponse(config.FRONTEND_DIR / "index.html")

    @app.get("/{asset_name}", include_in_schema=False)
    def serve_asset(asset_name: str):
        if asset_name.startswith("api"):
            raise HTTPException(status_code=404, detail="API route not found")
        candidate = (config.FRONTEND_DIR / asset_name).resolve()
        if candidate.parent == config.FRONTEND_DIR.resolve() and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(config.FRONTEND_DIR / "index.html")
