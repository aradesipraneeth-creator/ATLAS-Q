from datetime import datetime, timezone
import xml.etree.ElementTree as ET
from fastapi import APIRouter, Response, Query

from backend.services.scenario_service import build_scenario_timesteps
from backend.services.report_service import generate_csv_report, generate_html_printable_report
from backend.services.gnn_service import run_gnn_spatial_inference
from backend.services.lnn_service import run_lnn_temporal_forecast
from backend.services.flood_service import simulate_ap_flood_progression
from backend.services.disaster_service import solve_disaster_resource_allocation

router = APIRouter(prefix="/api/reports", tags=["Incident Reports"])


@router.get("/csv")
def download_csv_report(scenario: str = Query("kalbaishakhi")):
    """Generates and returns RFC-4180 CSV export of storm detections and kinematics."""
    data = build_scenario_timesteps(scenario)
    csv_content = generate_csv_report(data)
    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=atlasq_report_{scenario}.csv"}
    )


@router.get("/html")
def view_html_report(scenario: str = Query("kalbaishakhi")):
    """Generates and displays styled, printable HTML incident report."""
    data = build_scenario_timesteps(scenario)
    html_content = generate_html_printable_report(data)
    return Response(
        content=html_content,
        media_type="text/html"
    )


@router.get("/cap-xml")
def export_ndma_cap_xml(district: str = Query("Konaseema")):
    """
    Generates a valid OASIS Common Alerting Protocol (CAP v1.2) XML alert
    populated from live ST-GAT, CfC LNN, SCS-CN Flood, and QSA Shelter Dispatch outputs.
    """
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")
    identifier = f"ATLASQ-CAP-{district.upper().replace(' ', '')}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"

    gnn_out = run_gnn_spatial_inference(cyclone_wind_boost=1.0, rain_multiplier=1.6)
    districts = gnn_out["district_predictions"]
    target_d = next((d for d in districts if district.lower() in d["name"].lower()), districts[0])

    lnn_out = run_lnn_temporal_forecast(location_name=target_d["name"])
    outlook_30 = next((o for o in lnn_out["forecast_outlook"] if o["lead_minutes"] == 30), lnn_out["forecast_outlook"][0])

    flood_out = simulate_ap_flood_progression(rainfall_multiplier=1.6, storm_surge_m=2.2)
    basin = flood_out["basins"][0]
    qsa_out = solve_disaster_resource_allocation("shelter_dispatch", 12, 4)

    severity = "Severe" if target_d["risk_tier"] in ("CRITICAL", "HIGH") else "Moderate"

    alert = ET.Element("alert", xmlns="urn:oasis:names:tc:emergency:cap:1.2")
    ET.SubElement(alert, "identifier").text = identifier
    ET.SubElement(alert, "sender").text = "atlas-q-decision-support@research.local"
    ET.SubElement(alert, "sent").text = now_iso
    ET.SubElement(alert, "status").text = "Test"
    ET.SubElement(alert, "msgType").text = "Alert"
    ET.SubElement(alert, "scope").text = "Public"
    ET.SubElement(alert, "note").text = "ATLAS-Q Decision Support Prototype - Defer to IMD/NDMA"

    info = ET.SubElement(alert, "info")
    ET.SubElement(info, "category").text = "Met"
    ET.SubElement(info, "event").text = f"Cyclone, Heavy Rainfall & Flood Risk - {target_d['name']}"
    ET.SubElement(info, "urgency").text = "Expected"
    ET.SubElement(info, "severity").text = severity
    ET.SubElement(info, "certainty").text = "Likely"
    ET.SubElement(info, "senderName").text = "ATLAS-Q Research Decision Support"
    ET.SubElement(info, "headline").text = (
        f"ATLAS-Q Prototype Advisory: {target_d['name']} (ST-GAT Score {target_d['gnn_hazard_score']}/100)"
    )
    ET.SubElement(info, "description").text = (
        f"ST-GAT ({gnn_out['model_id']}) Hazard Score: {target_d['gnn_hazard_score']}/100 ({target_d['risk_tier']}). "
        f"CfC LNN ({lnn_out['model_id']}) +30m Outlook: {outlook_30['predicted_rain_mm_hr']} mm/hr rainfall, "
        f"{round(outlook_30['lightning_probability']*100, 1)}% lightning probability. "
        f"SCS-CN Flood ({flood_out['simulation_id']}) {basin['name']} peak depth: {basin['peak_water_depth_m']}m "
        f"across {basin['peak_inundated_area_km2']} km2. "
        f"QSA Shelter Dispatch Score: {qsa_out['quantum_inspired_solution']['objective_energy_score']:.4f} "
        f"(+{qsa_out['comparison_metrics']['energy_improvement_pct']}% vs Greedy)."
    )
    ET.SubElement(info, "instruction").text = (
        "Decision support prototype only. Defer all official warnings and evacuation orders to IMD and NDMA/SDMA."
    )

    area = ET.SubElement(info, "area")
    ET.SubElement(area, "areaDesc").text = f"{target_d['name']}, Andhra Pradesh ({target_d['basin']})"
    ET.SubElement(area, "circle").text = f"{target_d['lat']},{target_d['lon']} 25.0"

    xml_bytes = ET.tostring(alert, encoding="utf-8", xml_declaration=True)
    return Response(
        content=xml_bytes,
        media_type="application/xml",
        headers={"Content-Disposition": f"attachment; filename=atlasq_ndma_cap_{target_d['id'].lower()}.xml"}
    )


@router.get("/summary")
def get_report_summary(scenario: str = Query("kalbaishakhi")):
    """Returns JSON summary of scenario incident report."""
    data = build_scenario_timesteps(scenario)
    return {
        "status": "ok",
        "scenario": data.get("scenario"),
        "total_timesteps": data.get("total_steps"),
        "provenance": "SIMULATED_REPRODUCIBLE_SCENARIO"
    }
