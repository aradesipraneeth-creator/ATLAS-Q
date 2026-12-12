"""
ATLAS-Q Voice-to-Action Agent Service
Converts spoken or text commands into structured UI + backend actions:
  1. Intent & Parameter Extraction (Ollama / HF Serverless <= 1.5s, deterministic regex fallback)
  2. Autonomous Tool Execution (LNN, ST-GAT, SCS-CN Flood, QSA Solver, Sentinel Scan)
  3. Grounded Briefing + Concise Spoken Summary (<35 words) for browser speechSynthesis
"""

from __future__ import annotations
import json
import os
import re
import time
import urllib.request
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from backend.services.ap_pilot_data import AP_DISTRICTS
from backend.services.lnn_service import run_lnn_temporal_forecast
from backend.services.gnn_service import run_gnn_spatial_inference
from backend.services.flood_service import simulate_ap_flood_progression
from backend.services.disaster_service import solve_disaster_resource_allocation

LLM_TIMEOUT_SEC = 1.5

IMD_NDMA_NOTICE = (
    "DECISION-SUPPORT NOTICE: ATLAS-Q Voice Agent summarizes modelled research outputs. "
    "All official warnings and evacuation orders must defer to IMD and NDMA/SDMA."
)


class VoiceCommandRequest(BaseModel):
    transcript: str = Field(..., min_length=1, max_length=600)


class ExtractedIntent(BaseModel):
    target_page: str = "simulation"  # earth | predictive | simulation | research
    district: str = "Konaseema"
    rainfall_multiplier: float = 1.2
    storm_surge_m: float = 1.8
    actions: List[str] = Field(default_factory=list)
    extractor: str = "deterministic_regex_nlp"


def _deterministic_parse_transcript(transcript: str) -> ExtractedIntent:
    t = transcript.lower()

    # 1. Target page
    target_page = "simulation"
    if any(k in t for k in ("earth", "globe", "3d", "zoom to andhra", "pilot", "radar")):
        target_page = "earth"
    elif any(k in t for k in ("predictive", "river graph", "st-gat", "lnn", "lightning", "nowcast")):
        target_page = "predictive"
    elif any(k in t for k in ("research", "benchmark", "evaluation", "metrics", "methodology")):
        target_page = "research"
    elif any(k in t for k in ("simulat", "flood", "shelter", "qsa", "surge", "rain", "cap")):
        target_page = "simulation"

    # 2. District
    district = "Konaseema"
    for d in AP_DISTRICTS:
        short_name = d["name"].split("(")[0].strip().lower()
        if short_name in t:
            district = d["name"].split("(")[0].strip()
            break

    # 3. Rainfall multiplier (e.g. "1.6x", "1.8 x", "rainfall to 1.5")
    rain_mult = 1.2
    m_rain = re.search(r"(?:rain(?:fall)?\s*(?:to|at)?\s*)?(\d+(?:\.\d+)?)\s*x\b", t)
    if not m_rain:
        m_rain = re.search(r"rain(?:fall)?\s*(?:to|at|=)\s*(\d+(?:\.\d+)?)", t)
    if m_rain:
        rain_mult = max(0.6, min(2.2, float(m_rain.group(1))))

    # 4. Storm surge (e.g. "2.2m", "2.2 meters", "surge to 2.5")
    surge_m = 1.8
    m_surge = re.search(r"(\d+(?:\.\d+)?)\s*(?:m|meter|meters)\b", t)
    if not m_surge:
        m_surge = re.search(r"surge\s*(?:to|at|=)\s*(\d+(?:\.\d+)?)", t)
    if m_surge:
        surge_m = max(0.0, min(3.5, float(m_surge.group(1))))

    # 5. Executable actions
    actions: List[str] = []
    if target_page == "earth":
        actions.append("NAVIGATE_EARTH")
    elif target_page == "predictive":
        actions.append("NAVIGATE_PREDICTIVE")
    elif target_page == "research":
        actions.append("NAVIGATE_RESEARCH")
    else:
        actions.append("NAVIGATE_SIMULATION")

    if any(k in t for k in ("zoom", "konaseema", "kakinada", "krishna", "visakhapatnam", "pilot")):
        actions.append("ZOOM_DISTRICT")
    if m_rain or m_surge or any(k in t for k in ("flood", "simulat", "rain", "surge")):
        actions.append("SET_FLOOD_PARAMS")
    if any(k in t for k in ("shelter", "qsa", "optim", "dispatch", "allocat")):
        actions.append("RUN_QSA")
    if any(k in t for k in ("scan", "sentinel", "weather")):
        actions.append("TRIGGER_SCAN")
    if any(k in t for k in ("cap", "xml", "export", "ndma")):
        actions.append("EXPORT_CAP_XML")

    if len(actions) == 1:
        actions.extend(["SET_FLOOD_PARAMS", "RUN_QSA"])

    return ExtractedIntent(
        target_page=target_page,
        district=district,
        rainfall_multiplier=round(rain_mult, 2),
        storm_surge_m=round(surge_m, 2),
        actions=actions,
        extractor="deterministic_regex_nlp",
    )


def _try_llm_intent_extraction(transcript: str, fallback: ExtractedIntent) -> ExtractedIntent:
    """
    Tries local Ollama (qwen2.5:3b / llama3.2) or HF Serverless (Qwen/Qwen2.5-7B-Instruct)
    with a strict 1.5s timeout to refine intent JSON. Falls back seamlessly.
    """
    prompt = (
        "Extract JSON with keys target_page (earth|predictive|simulation|research), "
        "district, rainfall_multiplier (0.6-2.2), storm_surge_m (0.0-3.5) from: "
        f"{transcript!r}. Return ONLY valid JSON."
    )
    raw_text: Optional[str] = None
    extractor_name: Optional[str] = None

    for model_name in ("qwen2.5:3b", "llama3.2"):
        try:
            payload = json.dumps({
                "model": model_name,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": 0.0, "num_predict": 120},
            }).encode("utf-8")
            req = urllib.request.Request(
                "http://localhost:11434/api/generate",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=LLM_TIMEOUT_SEC) as resp:
                if resp.status == 200:
                    raw_text = (json.loads(resp.read().decode("utf-8")).get("response") or "").strip()
                    extractor_name = f"ollama:{model_name}"
                    break
        except Exception:
            break

    if not raw_text and os.getenv("HF_TOKEN"):
        try:
            payload = json.dumps({
                "inputs": prompt,
                "parameters": {"max_new_tokens": 120, "temperature": 0.05},
            }).encode("utf-8")
            req = urllib.request.Request(
                "https://api-inference.huggingface.co/models/Qwen/Qwen2.5-7B-Instruct",
                data=payload,
                headers={
                    "Authorization": f"Bearer {os.environ['HF_TOKEN']}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=LLM_TIMEOUT_SEC) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read().decode("utf-8"))
                    if isinstance(data, list) and data:
                        raw_text = (data[0].get("generated_text") or "").strip()
                        extractor_name = "hf:Qwen/Qwen2.5-7B-Instruct"
        except Exception:
            pass

    if raw_text:
        try:
            m_json = re.search(r"\{.*\}", raw_text, re.DOTALL)
            if m_json:
                parsed = json.loads(m_json.group(0))
                page = parsed.get("target_page", fallback.target_page)
                if page not in ("earth", "predictive", "simulation", "research"):
                    page = fallback.target_page
                rain = max(0.6, min(2.2, float(parsed.get("rainfall_multiplier", fallback.rainfall_multiplier))))
                surge = max(0.0, min(3.5, float(parsed.get("storm_surge_m", fallback.storm_surge_m))))
                return ExtractedIntent(
                    target_page=page,
                    district=str(parsed.get("district") or fallback.district),
                    rainfall_multiplier=round(rain, 2),
                    storm_surge_m=round(surge, 2),
                    actions=fallback.actions,
                    extractor=extractor_name or "llm_json",
                )
        except Exception:
            pass

    return fallback


async def execute_voice_command(transcript: str) -> Dict[str, Any]:
    """
    Executes the full Voice-to-Action pipeline:
      1. Intent & parameter extraction
      2. Backend tool execution (LNN, ST-GAT, SCS-CN Flood, QSA, Sentinel Scan)
      3. Grounded briefing + <35-word spoken_summary + structured ui_actions
    """
    from backend.services.automation_service import run_autonomous_scan
    from backend.services.copilot_service import run_agent_pipeline

    fallback_intent = _deterministic_parse_transcript(transcript)
    intent = _try_llm_intent_extraction(transcript, fallback_intent)
    unified = run_agent_pipeline(
        query=transcript,
        district=intent.district,
        rainfall_multiplier=intent.rainfall_multiplier,
        storm_surge_m=intent.storm_surge_m,
    )

    agent_trace: List[Dict[str, Any]] = []
    step_num = 1

    # 1. LNN Nowcast
    t0 = time.perf_counter()
    lnn_out = run_lnn_temporal_forecast(location_name=intent.district)
    outlook_30 = next((o for o in lnn_out["forecast_outlook"] if o["lead_minutes"] == 30), lnn_out["forecast_outlook"][0])
    agent_trace.append({
        "step": step_num,
        "tool": "CfC LNN Nowcast",
        "model_id": lnn_out["model_id"],
        "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
        "provenance": "PREDICTED",
        "summary": f"+30m rain {outlook_30['predicted_rain_mm_hr']} mm/hr, lightning {round(outlook_30['lightning_probability']*100, 1)}%",
    })
    step_num += 1

    # 2. ST-GAT River Graph
    t0 = time.perf_counter()
    gnn_out = run_gnn_spatial_inference(cyclone_wind_boost=1.0, rain_multiplier=intent.rainfall_multiplier)
    target_d = next(
        (d for d in gnn_out["district_predictions"] if intent.district.lower() in d["name"].lower()),
        gnn_out["district_predictions"][0],
    )
    agent_trace.append({
        "step": step_num,
        "tool": "ST-GAT River Graph",
        "model_id": gnn_out["model_id"],
        "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
        "provenance": "PREDICTED",
        "summary": f"{target_d['name']} hazard {target_d['gnn_hazard_score']}/100 ({target_d['risk_tier']})",
    })
    step_num += 1

    # 3. SCS-CN Flood
    t0 = time.perf_counter()
    flood_out = simulate_ap_flood_progression(
        rainfall_multiplier=intent.rainfall_multiplier,
        storm_surge_m=intent.storm_surge_m,
    )
    basin = flood_out["basins"][0]
    agent_trace.append({
        "step": step_num,
        "tool": "SCS-CN Flood",
        "model_id": flood_out["simulation_id"],
        "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
        "provenance": "SIMULATED",
        "summary": f"{basin['name']} peak depth {basin['peak_water_depth_m']}m ({basin['peak_inundated_area_km2']} km2)",
    })
    step_num += 1

    # 4. QSA Shelter Solver
    qsa_out = None
    if "RUN_QSA" in intent.actions or "SET_FLOOD_PARAMS" in intent.actions:
        t0 = time.perf_counter()
        qsa_out = solve_disaster_resource_allocation("shelter_dispatch", 12, 4)
        agent_trace.append({
            "step": step_num,
            "tool": "QSA Shelter Solver",
            "model_id": "atlasq-qsa-ising-v1.0",
            "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
            "provenance": "SIMULATED",
            "summary": f"Energy {qsa_out['quantum_inspired_solution']['objective_energy_score']:.3f} (+{qsa_out['comparison_metrics']['energy_improvement_pct']}% vs Greedy)",
        })
        step_num += 1

    # 5. Optional Sentinel Scan
    scan_out = None
    if "TRIGGER_SCAN" in intent.actions:
        t0 = time.perf_counter()
        scan_out = await run_autonomous_scan(
            trigger_source="voice_agent",
            rainfall_multiplier=intent.rainfall_multiplier,
        )
        agent_trace.append({
            "step": step_num,
            "tool": "Autonomous Sentinel Scan",
            "model_id": "atlasq-sentinel-v1.0",
            "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
            "provenance": scan_out["telemetry_provenance"],
            "summary": f"Scanned {scan_out['districts_scanned']} districts; {scan_out['flagged_count']} flagged",
        })

    # Build UI actions for React frontend
    ui_actions: List[Dict[str, Any]] = [
        {"type": "NAVIGATE", "page": intent.target_page},
        {
            "type": "SET_FLOOD_PARAMS",
            "district": intent.district,
            "rainfall_multiplier": intent.rainfall_multiplier,
            "storm_surge_m": intent.storm_surge_m,
        },
    ]
    if "RUN_QSA" in intent.actions:
        ui_actions.append({"type": "RUN_QSA", "problem_type": "shelter_dispatch"})
    if "TRIGGER_SCAN" in intent.actions:
        ui_actions.append({"type": "TRIGGER_SCAN"})
    if "EXPORT_CAP_XML" in intent.actions:
        ui_actions.append({"type": "EXPORT_CAP_XML", "district": intent.district})

    qsa_text = (
        f"QSA Shelter Dispatch achieved energy {qsa_out['quantum_inspired_solution']['objective_energy_score']:.3f} "
        f"(+{qsa_out['comparison_metrics']['energy_improvement_pct']}% vs Greedy)."
        if qsa_out
        else ""
    )
    answer = (
        f"**Voice Agent Briefing ({target_d['name']}):**\n"
        f"- **ST-GAT Hazard:** {target_d['gnn_hazard_score']}/100 ({target_d['risk_tier']})\n"
        f"- **CfC LNN +30m Outlook:** {outlook_30['predicted_rain_mm_hr']} mm/hr rain, "
        f"{round(outlook_30['lightning_probability']*100, 1)}% lightning probability\n"
        f"- **SCS-CN Flood ({intent.rainfall_multiplier}x rain, {intent.storm_surge_m}m surge):** "
        f"{basin['name']} peak depth {basin['peak_water_depth_m']}m across {basin['peak_inundated_area_km2']} km²\n"
        + (f"- **QSA Optimization:** {qsa_text}\n" if qsa_text else "")
        + f"\n_{IMD_NDMA_NOTICE}_"
    )

    spoken_summary = (
        f"{intent.district} hazard score is {target_d['gnn_hazard_score']} out of 100 "
        f"with {basin['peak_water_depth_m']} meter peak flood depth. "
        f"Simulation updated and shelter dispatch is ready."
    )

    return {
        "status": "ok",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "transcript": transcript,
        "extracted_params": intent.model_dump(),
        "ui_actions": unified.get("ui_actions") or ui_actions,
        "agent_trace": agent_trace,
        "answer": unified.get("answer", answer),
        "reply": unified.get("answer", answer),
        "message": unified.get("answer", answer),
        "spoken_summary": unified.get("spoken_summary", spoken_summary),
        "pending_approval": unified.get("pending_approval"),
        "simulation_results": {
            "flood": flood_out,
            "qsa": qsa_out,
            "scan": scan_out,
        },
        "disclaimer": IMD_NDMA_NOTICE,
    }
