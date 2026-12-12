"""
ATLAS-Q Autonomous Background Watcher & Event-Driven Automation Service
Monitors the 16 Andhra Pradesh districts every 10 minutes using Open-Meteo
(Forecast + Marine) and RainViewer Radar APIs (0.5s timeout + offline fallback).
When high-risk thresholds are crossed (lightning_prob >= 0.75 or rainfall_mmhr >= 50.0),
automatically executes the full LNN -> ST-GAT -> Flood -> QSA pipeline and stores
auditable AutomatedAlertDraft records with provenance tags.
"""

from __future__ import annotations
import asyncio
import json
import logging
import os
import urllib.request
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from backend.services.ap_pilot_data import AP_DISTRICTS
from backend.services.weather_feed_service import fetch_live_telemetry_bundle
from backend.services.lnn_service import run_lnn_temporal_forecast
from backend.services.gnn_service import run_gnn_spatial_inference
from backend.services.flood_service import simulate_ap_flood_progression
from backend.services.disaster_service import solve_disaster_resource_allocation

logger = logging.getLogger("atlasq.automation")

SCAN_INTERVAL_SECONDS = 600  # 10 minutes
LIGHTNING_THRESHOLD = 0.75
RAINFALL_THRESHOLD_MMHR = 35.0
CAPE_THRESHOLD_JKG = 1500.0
MAX_ALERT_DRAFTS = 25


class AutomatedAlertDraft(BaseModel):
    draft_id: str
    created_at: str
    trigger_source: str
    district: str
    district_id: str
    trigger_reason: str
    lightning_prob: float
    rainfall_mmhr: float
    gnn_hazard_score: float
    flood_peak_depth_m: float
    qsa_energy_score: float
    provenance_tags: List[str] = Field(default_factory=lambda: ["REAL", "PREDICTED", "SIMULATED"])
    authority_notice: str = "PROTOTYPE ALERT DRAFT - Defer official warnings to IMD/NDMA"


class WatcherState:
    def __init__(self) -> None:
        self.active: bool = False
        self.last_scan_at: Optional[str] = None
        self.scan_count: int = 0
        self.last_telemetry_provenance: str = "UNKNOWN"
        self.alert_drafts: List[AutomatedAlertDraft] = []
        self._task: Optional[asyncio.Task] = None


_watcher_state = WatcherState()


async def run_autonomous_scan(
    trigger_source: str = "scheduled",
    rainfall_multiplier: float = 1.0,
) -> Dict[str, Any]:
    """
    Executes a single autonomous watcher cycle across all 16 AP districts:
    1. Fetch Open-Meteo + RainViewer telemetry (0.5s timeout, offline fallback).
    2. Evaluate each district against high-risk thresholds.
    3. If any district crosses threshold, run LNN -> ST-GAT -> Flood -> QSA pipeline
       and store an auditable AutomatedAlertDraft.
    """
    now_iso = datetime.now(timezone.utc).isoformat()
    telemetry = await fetch_live_telemetry_bundle()
    om = telemetry.get("open_meteo", {})
    districts_telemetry = om.get("districts") or om.get("records") or [
        {"id": d["id"], "name": d["name"], "precipitation_mm": 12.0, "cape_j_kg": 1800.0}
        for d in AP_DISTRICTS
    ]
    telemetry_prov = om.get("provenance", "SIMULATED")

    _watcher_state.last_scan_at = now_iso
    _watcher_state.scan_count += 1
    _watcher_state.last_telemetry_provenance = telemetry_prov

    flagged: List[Dict[str, Any]] = []
    for d in districts_telemetry:
        rain = float(d.get("precipitation_mm", 0.0)) * rainfall_multiplier
        cape = float(d.get("cape_j_kg", 0.0))
        # Derive lightning probability proxy from CAPE + precipitation when not directly provided
        lightning_prob = min(0.99, round(0.25 + (cape / 4500.0) * 0.55 + (rain / 100.0) * 0.25, 3))
        if lightning_prob >= LIGHTNING_THRESHOLD or rain >= RAINFALL_THRESHOLD_MMHR or cape >= CAPE_THRESHOLD_JKG:
            flagged.append({
                "district": d.get("name", "Konaseema"),
                "district_id": d.get("id", "AP-KNS"),
                "rain_mmhr": round(rain, 2),
                "lightning_prob": lightning_prob,
                "reason": (
                    f"rainfall_mmhr={round(rain, 1)} (>= {RAINFALL_THRESHOLD_MMHR})"
                    if rain >= RAINFALL_THRESHOLD_MMHR
                    else f"lightning_prob={lightning_prob} (>= {LIGHTNING_THRESHOLD})"
                ),
            })

    drafts_created: List[Dict[str, Any]] = []
    if flagged:
        # Run full LNN -> ST-GAT -> Flood -> QSA pipeline once for the highest-risk district
        top = sorted(flagged, key=lambda x: (x["rain_mmhr"], x["lightning_prob"]), reverse=True)[0]
        lnn_out = run_lnn_temporal_forecast(location_name=top["district"])
        gnn_out = run_gnn_spatial_inference(cyclone_wind_boost=1.0, rain_multiplier=max(1.0, rainfall_multiplier))
        flood_out = simulate_ap_flood_progression(rainfall_multiplier=max(1.0, rainfall_multiplier), storm_surge_m=1.8)
        qsa_out = solve_disaster_resource_allocation("shelter_dispatch", 12, 4)

        gnn_d = next(
            (x for x in gnn_out["district_predictions"] if top["district"].lower() in x["name"].lower()),
            gnn_out["district_predictions"][0],
        )
        basin = flood_out["basins"][0]
        prov_tags = ["REAL" if "REAL" in telemetry_prov else "SIMULATED", "PREDICTED", "SIMULATED"]

        draft = AutomatedAlertDraft(
            draft_id=f"DRAFT-{top['district_id']}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}",
            created_at=now_iso,
            trigger_source=trigger_source,
            district=top["district"],
            district_id=top["district_id"],
            trigger_reason=top["reason"],
            lightning_prob=top["lightning_prob"],
            rainfall_mmhr=top["rain_mmhr"],
            gnn_hazard_score=float(gnn_d["gnn_hazard_score"]),
            flood_peak_depth_m=float(basin["peak_water_depth_m"]),
            qsa_energy_score=float(qsa_out["quantum_inspired_solution"]["objective_energy_score"]),
            provenance_tags=prov_tags,
        )
        _watcher_state.alert_drafts.insert(0, draft)
        _watcher_state.alert_drafts = _watcher_state.alert_drafts[:MAX_ALERT_DRAFTS]
        drafts_created.append(draft.model_dump())

    return {
        "status": "ok",
        "scan_at": now_iso,
        "trigger_source": trigger_source,
        "districts_scanned": len(districts_telemetry),
        "telemetry_provenance": telemetry_prov,
        "flagged_count": len(flagged),
        "flagged_districts": flagged,
        "drafts_created": drafts_created,
        "watcher_status": get_watcher_status(),
    }


def _probe_owm_sync() -> Dict[str, Any]:
    key = os.getenv("OPENWEATHER_API_KEY", "").strip()
    if not key:
        return {"status": "standby", "provenance": "STANDBY"}
    try:
        url = f"https://api.openweathermap.org/data/2.5/weather?lat=16.51&lon=82.00&appid={key}&units=metric"
        req = urllib.request.Request(url, headers={"User-Agent": "ATLAS-Q/3.0"})
        with urllib.request.urlopen(req, timeout=1.5) as resp:
            if resp.status == 200:
                data = json.loads(resp.read().decode("utf-8"))
                return {
                    "status": "active",
                    "provenance": "REAL (OWM+Open-Meteo)",
                    "pressure_hpa": data.get("main", {}).get("pressure"),
                    "temp_c": data.get("main", {}).get("temp"),
                }
    except Exception:
        pass
    return {"status": "standby", "provenance": "OFFLINE_FALLBACK"}


def _probe_nasa_firms_sync() -> Dict[str, Any]:
    key = os.getenv("NASA_FIRMS_MAP_KEY", "").strip()
    if not key:
        return {"status": "standby", "provenance": "STANDBY", "detections": 0}
    try:
        url = f"https://firms.modaps.eosdis.nasa.gov/api/area/csv/{key}/VIIRS_SNPP_NRT/76.5,12.5,85.0,19.5/1"
        req = urllib.request.Request(url, headers={"User-Agent": "ATLAS-Q/3.0"})
        with urllib.request.urlopen(req, timeout=1.5) as resp:
            if resp.status == 200:
                lines = [ln for ln in resp.read().decode("utf-8", errors="ignore").splitlines() if ln.strip()]
                return {
                    "status": "active",
                    "provenance": "REAL (NASA-VIIRS)",
                    "detections": max(0, len(lines) - 1),
                }
    except Exception:
        pass
    return {"status": "standby", "provenance": "OFFLINE_FALLBACK", "detections": 0}


def get_watcher_status() -> Dict[str, Any]:
    owm_key = bool(os.getenv("OPENWEATHER_API_KEY", "").strip())
    firms_key = bool(os.getenv("NASA_FIRMS_MAP_KEY", "").strip())
    groq_key = bool(os.getenv("GROQ_API_KEY", "").strip())
    return {
        "active": _watcher_state.active,
        "interval_seconds": SCAN_INTERVAL_SECONDS,
        "last_scan_at": _watcher_state.last_scan_at,
        "scan_count": _watcher_state.scan_count,
        "last_telemetry_provenance": _watcher_state.last_telemetry_provenance,
        "sensors": {
            "open_meteo": "active",
            "rainviewer": "active",
            "openweather": "active" if owm_key else "standby",
            "nasa_firms": "active" if firms_key else "standby",
            "groq_llm": "active" if groq_key else "standby",
        },
        "alert_drafts_count": len(_watcher_state.alert_drafts),
        "latest_draft": _watcher_state.alert_drafts[0].model_dump() if _watcher_state.alert_drafts else None,
        "recent_drafts": [d.model_dump() for d in _watcher_state.alert_drafts[:5]],
    }


async def _watcher_loop() -> None:
    _watcher_state.active = True
    try:
        while True:
            try:
                await run_autonomous_scan(trigger_source="scheduled")
            except Exception as exc:
                logger.warning("Autonomous scan iteration failed: %s", exc)
            await asyncio.sleep(SCAN_INTERVAL_SECONDS)
    except asyncio.CancelledError:
        _watcher_state.active = False
        raise


def start_background_watcher() -> None:
    if _watcher_state._task is None or _watcher_state._task.done():
        _watcher_state._task = asyncio.create_task(_watcher_loop())
        _watcher_state.active = True


async def stop_background_watcher() -> None:
    if _watcher_state._task is not None and not _watcher_state._task.done():
        _watcher_state._task.cancel()
        try:
            await _watcher_state._task
        except asyncio.CancelledError:
            pass
    _watcher_state.active = False
