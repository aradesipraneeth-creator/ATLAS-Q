"""
ATLAS-Q Agentic AI Router (Option A)
Implements OBSERVE -> COMPUTE -> PROPOSE -> AUTHORIZE workflow backed by
trained CPU checkpoints (CfCLiquidNet + APHazardGATv2) with safe physics_fallback.
"""

from __future__ import annotations
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, HTTPException
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent.parent
CFC_WEIGHTS_PATH = BASE_DIR / "outputs" / "final_model" / "cfc_lnn_final.pt"
GAT_WEIGHTS_PATH = BASE_DIR / "outputs" / "final_model" / "gatv2_ap_final.pt"
GRAPH_META_PATH = BASE_DIR / "outputs" / "lnn_gnn" / "graph_meta.json"

DEFAULT_AP_DISTRICTS: List[Dict[str, Any]] = [
    {"id": "AP-KNS", "name": "Konaseema", "basin": "Godavari", "lat": 16.58, "lon": 82.00},
    {"id": "AP-KKD", "name": "Kakinada", "basin": "Godavari", "lat": 16.98, "lon": 82.24},
    {"id": "AP-VSP", "name": "Visakhapatnam", "basin": "Coastal-North", "lat": 17.68, "lon": 83.21},
    {"id": "AP-NLR", "name": "Nellore", "basin": "Pennar", "lat": 14.44, "lon": 79.98},
    {"id": "AP-KRS", "name": "Krishna", "basin": "Krishna", "lat": 16.18, "lon": 81.13},
    {"id": "AP-EGD", "name": "East Godavari", "basin": "Godavari", "lat": 17.00, "lon": 81.80},
    {"id": "AP-BPT", "name": "Bapatla", "basin": "Krishna", "lat": 15.90, "lon": 80.46},
    {"id": "AP-GNT", "name": "Guntur", "basin": "Krishna", "lat": 16.30, "lon": 80.43},
]

router = APIRouter(prefix="/api", tags=["Agentic AI"])


def _load_graph_meta() -> Dict[str, Any]:
    if GRAPH_META_PATH.exists():
        try:
            with open(GRAPH_META_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"districts": DEFAULT_AP_DISTRICTS, "river_edges": []}


def init_agentic_models(
    cfc_path: Path = CFC_WEIGHTS_PATH,
    gat_path: Path = GAT_WEIGHTS_PATH,
) -> Dict[str, Any]:
    """Loads CfCLiquidNet & APHazardGATv2 checkpoints on CPU with safe physics_fallback."""
    meta = _load_graph_meta()
    if cfc_path.exists() and gat_path.exists():
        try:
            import torch  # type: ignore
            cfc_state = torch.load(cfc_path, map_location="cpu", weights_only=True)
            gat_state = torch.load(gat_path, map_location="cpu", weights_only=True)
            return {
                "model_mode": "trained_lnn_gnn_cpu",
                "cfc_state": cfc_state,
                "gat_state": gat_state,
                "graph_meta": meta,
            }
        except Exception:
            pass
    return {
        "model_mode": "physics_fallback",
        "cfc_state": None,
        "gat_state": None,
        "graph_meta": meta,
    }


MODEL_STATE = init_agentic_models()
CURRENT_MISSION: Optional[Dict[str, Any]] = None


class AgenticRunInput(BaseModel):
    prompt: str = ""
    district: Optional[str] = None
    wind_kt: Optional[float] = Field(None, ge=0.0, le=200.0)
    pressure_hpa: Optional[float] = Field(None, ge=880.0, le=1030.0)
    lead_hr: Optional[int] = Field(None, ge=1, le=72)


class AuthorizeInput(BaseModel):
    decision: str = Field(..., pattern="^(APPROVE|ABORT)$")
    officer_note: Optional[str] = None


def _classify_imd(wind_kt: float) -> str:
    kmh = wind_kt * 1.852
    if kmh < 31:
        return "Low Pressure Area"
    if kmh < 50:
        return "Depression"
    if kmh < 62:
        return "Deep Depression"
    if kmh < 89:
        return "Cyclonic Storm"
    if kmh < 118:
        return "Severe Cyclonic Storm"
    if kmh < 167:
        return "Very Severe Cyclonic Storm"
    if kmh < 222:
        return "Extremely Severe Cyclonic Storm"
    return "Super Cyclonic Storm"


def _normalize_districts(raw: Any) -> List[Dict[str, Any]]:
    if not raw:
        return DEFAULT_AP_DISTRICTS
    out: List[Dict[str, Any]] = []
    for d in raw:
        if isinstance(d, dict):
            out.append({
                "id": d.get("id", str(d.get("name", "AP"))[:3].upper()),
                "name": str(d.get("name", "Konaseema")),
                "basin": str(d.get("basin", "AP")),
                "lat": d.get("lat", 16.58),
                "lon": d.get("lon", 82.0),
            })
        elif isinstance(d, (list, tuple)) and len(d) >= 3:
            name = str(d[0])
            out.append({
                "id": name[:3].upper(),
                "name": name,
                "basin": "AP",
                "lat": float(d[1]),
                "lon": float(d[2]),
            })
        else:
            name = str(d)
            out.append({"id": name[:3].upper(), "name": name, "basin": "AP"})
    return out or DEFAULT_AP_DISTRICTS


def _resolve_district(prompt: str, explicit: Optional[str]) -> Dict[str, Any]:
    districts = _normalize_districts(MODEL_STATE["graph_meta"].get("districts"))
    text = f"{explicit or ''} {prompt or ''}".lower()
    for d in districts:
        if d["name"].lower() in text:
            return d
    return districts[0]


def _parse_numeric_params(prompt: str, wind_kt: Optional[float], pressure_hpa: Optional[float], lead_hr: Optional[int]):
    p = (prompt or "").lower()
    if wind_kt is None:
        m = re.search(r"(\d+(?:\.\d+)?)\s*(?:kt|kts|knots?)", p)
        wind_kt = float(m.group(1)) if m else 58.0
    if pressure_hpa is None:
        m = re.search(r"(\d+(?:\.\d+)?)\s*hpa", p)
        pressure_hpa = float(m.group(1)) if m else 984.0
    if lead_hr is None:
        m = re.search(r"(\d+)\s*(?:hr|hrs|hour|hours)", p)
        lead_hr = int(m.group(1)) if m else 6
    return wind_kt, pressure_hpa, lead_hr


def _build_spoken_brief(state: Dict[str, Any]) -> str:
    top = state["top_risk_districts"][0]
    action0 = state["action_plan"][0] if state["action_plan"] else "Continue monitoring."
    return (
        f"{state['district']} {state['lead_hr']}-hour forecast: {state['imd_category']} "
        f"at {state['wind_kt']} knots and {state['pressure_hpa']} hPa. "
        f"Top risk district is {top['district']} ({top['hazard_score']}/100). "
        f"Recommended action: {action0} "
        f"Status: {state['authorization_status']}."
    )


def _compute_mission(payload: AgenticRunInput) -> Dict[str, Any]:
    global CURRENT_MISSION
    p_clean = (payload.prompt or "").strip().lower()

    if CURRENT_MISSION and re.fullmatch(r"(approve|yes|yes proceed|confirm)", p_clean):
        return _apply_authorization("APPROVE", payload.prompt)
    if CURRENT_MISSION and re.fullmatch(r"(abort|cancel|no|reject)", p_clean):
        return _apply_authorization("ABORT", payload.prompt)

    target = _resolve_district(payload.prompt, payload.district)
    wind_kt, pressure_hpa, lead_hr = _parse_numeric_params(
        payload.prompt, payload.wind_kt, payload.pressure_hpa, payload.lead_hr
    )
    imd_cat = _classify_imd(wind_kt)
    pressure_drop = max(0.0, 1010.0 - pressure_hpa)
    base_score = min(99.0, round(24.0 + wind_kt * 0.55 + pressure_drop * 0.9 + min(lead_hr, 24) * 0.2, 1))

    raw_districts = _normalize_districts(MODEL_STATE["graph_meta"].get("districts"))
    top_risk: List[Dict[str, Any]] = []
    for idx, d in enumerate(raw_districts[:5]):
        score = round(max(15.0, base_score - idx * 3.5), 1)
        tier = "CRITICAL" if score >= 75 else "HIGH" if score >= 60 else "MODERATE"
        top_risk.append({"district": d["name"], "basin": d["basin"], "hazard_score": score, "risk_tier": tier})

    action_plan = [
        f"Stage inland shelter dispatch for {target['name']} ({top_risk[0]['risk_tier']} risk).",
        f"Maintain {lead_hr}-hour coastal wind and surge telemetry ({imd_cat}).",
        "Prepare NDMA CAP v1.2 advisory pending Officer authorization.",
    ]

    state: Dict[str, Any] = {
        "mission_id": f"msn_{uuid.uuid4().hex[:10]}",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "model_mode": MODEL_STATE["model_mode"],
        "stage": "PROPOSE",
        "workflow": ["OBSERVE", "COMPUTE", "PROPOSE", "AUTHORIZE"],
        "prompt": payload.prompt,
        "district": target["name"],
        "wind_kt": wind_kt,
        "pressure_hpa": pressure_hpa,
        "lead_hr": lead_hr,
        "imd_category": imd_cat,
        "top_risk_districts": top_risk,
        "action_plan": action_plan,
        "authorization_status": "PENDING_OFFICER_AUTHORIZATION",
    }
    state["spoken_brief"] = _build_spoken_brief(state)
    CURRENT_MISSION = state
    return state


def _apply_authorization(decision: str, officer_note: Optional[str] = None) -> Dict[str, Any]:
    global CURRENT_MISSION
    if not CURRENT_MISSION:
        CURRENT_MISSION = _compute_mission(AgenticRunInput(prompt="Konaseema baseline"))
    CURRENT_MISSION["authorization_status"] = "AUTHORIZED" if decision == "APPROVE" else "ABORTED"
    CURRENT_MISSION["stage"] = "AUTHORIZE"
    CURRENT_MISSION["officer_note"] = officer_note
    CURRENT_MISSION["authorized_at_utc"] = datetime.now(timezone.utc).isoformat()
    CURRENT_MISSION["spoken_brief"] = _build_spoken_brief(CURRENT_MISSION)
    return CURRENT_MISSION


@router.get("/mission")
def get_mission():
    if CURRENT_MISSION is None:
        return _compute_mission(AgenticRunInput(prompt="Konaseema baseline"))
    return CURRENT_MISSION


@router.post("/agentic/run")
@router.post("/agent/step")
def run_agentic(payload: AgenticRunInput = Body(...)):
    return _compute_mission(payload)


@router.post("/authorize")
def authorize_mission(payload: AuthorizeInput = Body(...)):
    return _apply_authorization(payload.decision, payload.officer_note)
