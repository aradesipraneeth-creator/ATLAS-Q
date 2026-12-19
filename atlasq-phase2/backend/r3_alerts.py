"""R3 — Impact-Based Kakinada Ward Alerts, GeoJSON, 1-Page PDF + PNG Snapshot & Sandbox Dispatch."""

from __future__ import annotations

import io
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List

import numpy as np
import requests
from PIL import Image, ImageDraw
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from backend import config, r2_flood

# 6 Kakinada wards/villages with elevation sensitivity & population exposure
KAKINADA_WARDS: List[Dict[str, Any]] = [
    {"ward_id": "KKD-W1", "name": "Port & Fishing Harbour", "lat": 16.9685, "lon": 82.2665, "population": 14800, "vuln_factor": 1.28},
    {"ward_id": "KKD-W2", "name": "Jagannaickpur Lowland", "lat": 16.9522, "lon": 82.2391, "population": 18200, "vuln_factor": 1.22},
    {"ward_id": "KKD-W3", "name": "Suryaraopeta", "lat": 16.9891, "lon": 82.2475, "population": 21500, "vuln_factor": 0.96},
    {"ward_id": "KKD-W4", "name": "Ramaraopeta", "lat": 16.9760, "lon": 82.2260, "population": 19600, "vuln_factor": 0.92},
    {"ward_id": "KKD-W5", "name": "Sarpavaram", "lat": 17.0185, "lon": 82.2375, "population": 16400, "vuln_factor": 0.84},
    {"ward_id": "KKD-W6", "name": "Vakalapudi", "lat": 17.0240, "lon": 82.2610, "population": 12900, "vuln_factor": 1.08},
]


def _ward_risk_tier(depth_m: float) -> str:
    if depth_m >= 0.45:
        return "RED"
    if depth_m >= 0.22:
        return "ORANGE"
    if depth_m >= 0.10:
        return "YELLOW"
    return "GREEN"


def _compute_ward_impacts(rain_mm: float, base_max_depth: float) -> List[Dict[str, Any]]:
    impacts: List[Dict[str, Any]] = []
    for w in KAKINADA_WARDS:
        depth = round(base_max_depth * w["vuln_factor"] * 0.72, 3)
        tier = _ward_risk_tier(depth)
        exposed_pct = min(0.95, round(depth / 0.85, 3))
        impacts.append(
            {
                "ward_id": w["ward_id"],
                "name": w["name"],
                "lat": w["lat"],
                "lon": w["lon"],
                "population": w["population"],
                "estimated_depth_m": depth,
                "exposed_population": int(round(w["population"] * exposed_pct)),
                "risk_tier": tier,
            }
        )
    return impacts


def get_scenarios() -> Dict[str, Any]:
    """Compare all 6 Kakinada wards side-by-side across 50, 100, and 150 mm."""
    rain_levels = (50, 100, 150)
    sims = {mm: r2_flood.simulate_flood(float(mm)) for mm in rain_levels}

    wards_out: List[Dict[str, Any]] = []
    for w in KAKINADA_WARDS:
        entry: Dict[str, Any] = {
            "ward_id": w["ward_id"],
            "name": w["name"],
            "lat": w["lat"],
            "lon": w["lon"],
            "population": w["population"],
            "scenarios": {},
        }
        for mm in rain_levels:
            depth = round(sims[mm]["max_depth_m"] * w["vuln_factor"] * 0.72, 3)
            exposed_pct = min(0.95, round(depth / 0.85, 3))
            entry["scenarios"][str(mm)] = {
                "rain_mm": mm,
                "depth_m": depth,
                "exposed_population": int(round(w["population"] * exposed_pct)),
                "risk_tier": _ward_risk_tier(depth),
            }
        wards_out.append(entry)

    return {
        "region": "Kakinada",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "rain_levels_mm": list(rain_levels),
        "wards": wards_out,
        "summary_by_rain": {
            str(mm): {
                "max_depth_m": sims[mm]["max_depth_m"],
                "flooded_area_km2": sims[mm]["flooded_area_km2"],
                "iou_vs_past_event": sims[mm]["iou_vs_past_event"],
            }
            for mm in rain_levels
        },
    }


def build_geojson(rain_mm: float = 100.0) -> Dict[str, Any]:
    sim = r2_flood.simulate_flood(rain_mm)
    impacts = _compute_ward_impacts(rain_mm, sim["max_depth_m"])
    features = []
    for w in impacts:
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [w["lon"], w["lat"]]},
                "properties": {
                    "ward_id": w["ward_id"],
                    "name": w["name"],
                    "rain_mm": float(rain_mm),
                    "estimated_depth_m": w["estimated_depth_m"],
                    "population": w["population"],
                    "exposed_population": w["exposed_population"],
                    "risk_tier": w["risk_tier"],
                    "flooded_area_km2": sim["flooded_area_km2"],
                    "iou_vs_past_event": sim["iou_vs_past_event"],
                },
            }
        )
    return {
        "type": "FeatureCollection",
        "name": f"atlasq_kakinada_{int(rain_mm)}mm",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "features": features,
    }


def render_map_snapshot_png(sim: Dict[str, Any], impacts: List[Dict[str, Any]]) -> bytes:
    """Render a crisp lightweight PNG flood/ward snapshot for PDF embedding."""
    w_px, h_px = 560, 260
    img = Image.new("RGB", (w_px, h_px), (238, 241, 246))
    draw = ImageDraw.Draw(img)

    # Left half: 8x8 flood depth heatmap
    grid = np.asarray(sim["preview_grid_8x8"], dtype=np.float64)
    gmax = max(0.25, float(grid.max()))
    cell = 26
    ox, oy = 24, 34
    draw.text((ox, 12), f"Flood Depth Grid ({int(sim['rain_mm'])} mm / 24h)", fill=(22, 33, 52))
    for r in range(grid.shape[0]):
        for c in range(grid.shape[1]):
            frac = min(1.0, float(grid[r, c]) / gmax)
            red = int(235 - frac * 170)
            green = int(242 - frac * 155)
            blue = int(250 - frac * 45)
            if frac > 0.65:
                red, green, blue = 240, 90, 40  # coral highlight for peak zones
            x0, y0 = ox + c * cell, oy + r * cell
            draw.rectangle([x0, y0, x0 + cell - 1, y0 + cell - 1], fill=(red, green, blue))

    # Right half: Ward risk tier bars
    rx = 265
    draw.text((rx, 12), "Kakinada Ward Impact Tiers", fill=(22, 33, 52))
    tier_color = {
        "RED": (220, 53, 69),
        "ORANGE": (240, 90, 40),
        "YELLOW": (235, 179, 5),
        "GREEN": (34, 160, 107),
    }
    for i, ward in enumerate(impacts):
        y = 38 + i * 34
        col = tier_color.get(ward["risk_tier"], (100, 116, 139))
        bar_w = int(min(180, ward["estimated_depth_m"] * 220))
        draw.rectangle([rx, y + 12, rx + 250, y + 25], fill=(222, 227, 235))
        draw.rectangle([rx, y + 12, rx + max(10, bar_w), y + 25], fill=col)
        draw.text((rx, y - 2), f"{ward['name'][:22]} ({ward['estimated_depth_m']}m {ward['risk_tier']})", fill=(22, 33, 52))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def build_pdf_bulletin(rain_mm: float = 100.0) -> bytes:
    """Generate a clean 1-page ReportLab PDF bulletin with embedded PNG snapshot."""
    sim = r2_flood.simulate_flood(rain_mm)
    impacts = _compute_ward_impacts(rain_mm, sim["max_depth_m"])
    png_bytes = render_map_snapshot_png(sim, impacts)

    buf = io.BytesIO()
    pdf = canvas.Canvas(buf, pagesize=A4)
    width, height = A4

    # Header band
    pdf.setFillColorRGB(240 / 255, 90 / 255, 40 / 255)
    pdf.rect(0, height - 68, width, 68, fill=1, stroke=0)
    pdf.setFillColorRGB(1, 1, 1)
    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawString(36, height - 34, "ATLAS-Q Phase-2 — Impact-Based Flood Bulletin")
    pdf.setFont("Helvetica", 10)
    pdf.drawString(36, height - 52, f"Kakinada District (16.9891°N, 82.2475°E) | Scenario: {int(rain_mm)} mm / 24h | Team Quantum Leapers ({config.TEAM_ID})")

    # KPI summary line
    pdf.setFillColorRGB(0.1, 0.14, 0.22)
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(36, height - 98, "Simulation & Optimization Summary")
    pdf.setFont("Helvetica", 10)
    pdf.drawString(36, height - 116, f"Max Depth: {sim['max_depth_m']} m   |   Flooded Area: {sim['flooded_area_km2']} km²   |   Past-Event IoU: {sim['iou_vs_past_event']}   |   Runtime: {sim['runtime_ms']} ms")
    q = sim["comparison"]["qubo_sa"]
    g = sim["comparison"]["classical_greedy"]
    pdf.drawString(36, height - 134, f"QUBO/SA Energy: {q['energy_cost_kwh']} kWh (vs Greedy {g['energy_cost_kwh']} kWh)   |   Peak Depth Reduction: {sim['depth_reduction_vs_greedy_pct']}%")

    # Embedded PNG snapshot
    img_reader = ImageReader(io.BytesIO(png_bytes))
    pdf.drawImage(img_reader, 36, height - 405, width=width - 72, height=245, preserveAspectRatio=True, mask="auto")

    # Ward table
    y = height - 432
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(36, y, "6 Kakinada Wards — Exposure Breakdown")
    y -= 20
    pdf.setFont("Helvetica-Bold", 9)
    pdf.drawString(36, y, "Ward")
    pdf.drawString(230, y, "Population")
    pdf.drawString(320, y, "Est. Depth")
    pdf.drawString(410, y, "Exposed")
    pdf.drawString(495, y, "Tier")
    pdf.setFont("Helvetica", 9)
    for w in impacts:
        y -= 18
        pdf.drawString(36, y, f"{w['ward_id']}  {w['name']}")
        pdf.drawString(230, y, f"{w['population']:,}")
        pdf.drawString(320, y, f"{w['estimated_depth_m']:.3f} m")
        pdf.drawString(410, y, f"{w['exposed_population']:,}")
        pdf.drawString(495, y, w["risk_tier"])

    # Footer disclaimer
    pdf.setFont("Helvetica-Oblique", 8)
    pdf.setFillColorRGB(0.35, 0.4, 0.48)
    pdf.drawString(36, 40, f"Generated UTC: {datetime.now(timezone.utc).isoformat()} | Decision-support prototype only. Defer official warnings to IMD/NDMA/SDMA.")

    pdf.showPage()
    pdf.save()
    return buf.getvalue()


def dispatch_alert(
    ward_id: str,
    rain_mm: float,
    message: str,
    language: str,
    actor: str,
) -> Dict[str, Any]:
    """Sandbox officer alert dispatch (Telegram if configured, else deterministic dry-run receipt)."""
    sim = r2_flood.simulate_flood(rain_mm)
    impacts = _compute_ward_impacts(rain_mm, sim["max_depth_m"])
    target = next((w for w in impacts if w["ward_id"] == ward_id), impacts[0])
    receipt_id = f"DSP-{uuid.uuid4().hex[:10].upper()}"
    text = f"[ATLAS-Q {target['risk_tier']}] {target['name']} ({int(rain_mm)}mm): {message}"

    mode = "dry_run"
    delivered = False
    if config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID:
        try:
            url = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/sendMessage"
            resp = requests.post(
                url,
                json={"chat_id": config.TELEGRAM_CHAT_ID, "text": text},
                timeout=config.HTTP_TIMEOUT_SECONDS,
            )
            if resp.status_code == 200:
                mode = "telegram_sandbox"
                delivered = True
        except Exception:
            mode = "dry_run_fallback"

    return {
        "receipt_id": receipt_id,
        "mode": mode,
        "delivered": delivered,
        "dispatched_by": actor,
        "ward": target,
        "rain_mm": float(rain_mm),
        "language": language,
        "message_preview": text,
        "snapshot": {
            "max_depth_m": sim["max_depth_m"],
            "flooded_area_km2": sim["flooded_area_km2"],
            "iou_vs_past_event": sim["iou_vs_past_event"],
        },
        "dispatched_at_utc": datetime.now(timezone.utc).isoformat(),
    }
