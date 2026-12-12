"""
Automated verification tests for ATLAS-Q LNN, GNN, Flood, Agentic Copilot, Telemetry, CAP-XML, Evaluation, and AP Pilot services.
"""

import unittest
import xml.etree.ElementTree as ET
from backend.services.ap_pilot_data import AP_DISTRICTS, AP_RIVER_EDGES, REGION_COVERAGE_METADATA
from backend.services.lnn_service import run_lnn_temporal_forecast
from backend.services.gnn_service import run_gnn_spatial_inference
from backend.services.flood_service import simulate_ap_flood_progression, scs_runoff_depth_mm
from backend.services.copilot_service import query_disaster_copilot
from backend.services.evaluation_service import get_model_evaluation_report
from backend.services.weather_feed_service import fetch_live_telemetry_bundle_sync
from backend.routes.reports import export_ndma_cap_xml


class TestAtlasQIntelligencePipeline(unittest.TestCase):
    def test_region_modes_and_ap_pilot(self):
        self.assertIn("india", REGION_COVERAGE_METADATA)
        self.assertIn("andhra_pradesh", REGION_COVERAGE_METADATA)
        self.assertEqual(len(AP_DISTRICTS), 16)
        self.assertGreaterEqual(len(AP_RIVER_EDGES), 8)

    def test_lnn_causal_rollout(self):
        res = run_lnn_temporal_forecast("Konaseema (AP-KNS)")
        self.assertEqual(res["model_id"], "atlasq-lnn-cfc-v1.0.0")
        self.assertEqual(len(res["forecast_outlook"]), 3)
        for item in res["forecast_outlook"]:
            self.assertGreaterEqual(item["lightning_probability"], 0.0)
            self.assertLessEqual(item["lightning_probability"], 1.0)

    def test_gnn_spatial_graph_inference(self):
        res = run_gnn_spatial_inference(cyclone_wind_boost=1.2, rain_multiplier=1.3)
        self.assertEqual(res["graph_stats"]["num_nodes"], 16)
        self.assertGreater(res["graph_stats"]["num_edges"], 16)
        self.assertEqual(len(res["district_predictions"]), 16)

    def test_hydrological_flood_simulation(self):
        self.assertGreater(scs_runoff_depth_mm(200.0, 84), 100.0)
        res = simulate_ap_flood_progression(rainfall_multiplier=1.4, storm_surge_m=2.0)
        self.assertEqual(len(res["basins"]), 3)
        for b in res["basins"]:
            self.assertGreater(b["peak_water_depth_m"], 0.0)
            self.assertEqual(len(b["progression"]), 6)

    def test_disaster_copilot_grounding(self):
        res = query_disaster_copilot("Which Andhra Pradesh districts intersect this cyclone scenario?")
        self.assertIn("Andhra Pradesh", res["answer"])
        self.assertGreater(len(res["evidence"]), 0)
        self.assertIn("DECISION-SUPPORT NOTICE", res["disclaimer"])

    def test_evaluation_report(self):
        res = get_model_evaluation_report()
        self.assertEqual(res["evaluation_status"], "PROTOTYPE_HISTORICAL_REPLAY_BENCHMARK")
        self.assertEqual(len(res["lightning_evaluation"]["windows"]), 3)

    def test_agentic_copilot_trace_and_validation(self):
        res = query_disaster_copilot(
            "Assess Konaseema cyclone landfall impact and optimal shelter dispatch",
            region="andhra_pradesh",
            rainfall_multiplier=1.6,
            storm_surge_m=2.2,
        )
        self.assertIn("plan", res)
        self.assertIn("agent_trace", res)
        self.assertEqual(len(res["agent_trace"]), 5)
        tools = [s["tool"] for s in res["agent_trace"]]
        self.assertEqual(
            tools,
            ["CfC LNN", "ST-GAT River Graph", "SCS-CN Flood", "QSA Optimizer", "Provenance Guardrail"],
        )
        self.assertTrue(res["validation"]["grounded_in_tool_outputs"])
        self.assertTrue(res["validation"]["human_authority_deferral"])

    def test_ndma_cap_xml_endpoint(self):
        resp = export_ndma_cap_xml(district="Konaseema")
        self.assertEqual(resp.media_type, "application/xml")
        root = ET.fromstring(resp.body.decode("utf-8"))
        ns = {"cap": "urn:oasis:names:tc:emergency:cap:1.2"}
        self.assertEqual(root.find("cap:status", ns).text, "Test")
        self.assertEqual(
            root.find("cap:note", ns).text,
            "ATLAS-Q Decision Support Prototype - Defer to IMD/NDMA",
        )
        headline = root.find("cap:info/cap:headline", ns).text
        self.assertIn("Konaseema", headline)

    def test_open_source_telemetry_fallback(self):
        bundle = fetch_live_telemetry_bundle_sync()
        self.assertIn(bundle["provenance"], ("REAL", "SIMULATED"))
        self.assertEqual(bundle["open_meteo"]["station_count"], 16)


    def test_voice_action_agent(self):
        from fastapi.testclient import TestClient
        from backend.main import app
        client = TestClient(app)
        resp = client.post(
            "/api/agent/voice-command",
            json={
                "transcript": "Zoom into Konaseema, set rainfall to 1.6x and storm surge to 2.2 meters, and optimize shelters"
            },
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["extracted_params"]["district"], "Konaseema")
        self.assertAlmostEqual(body["extracted_params"]["rainfall_multiplier"], 1.6, places=2)
        self.assertAlmostEqual(body["extracted_params"]["storm_surge_m"], 2.2, places=2)
        self.assertTrue(len(body["ui_actions"]) >= 2)
        self.assertTrue(len(body["agent_trace"]) >= 3)
        self.assertIn("IMD", body["disclaimer"])
        self.assertTrue(len(body["spoken_summary"].split()) <= 35)

    def test_automation_sentinel_scan(self):
        from fastapi.testclient import TestClient
        from backend.main import app
        client = TestClient(app)
        scan_resp = client.post("/api/automation/scan-now?rainfall_multiplier=1.6")
        self.assertEqual(scan_resp.status_code, 200)
        scan_body = scan_resp.json()
        self.assertEqual(scan_body["status"], "ok")
        self.assertEqual(scan_body["districts_scanned"], 16)

        status_resp = client.get("/api/automation/status")
        self.assertEqual(status_resp.status_code, 200)
        self.assertEqual(status_resp.json()["status"], "ok")

    def test_imd_rag_and_copilot_ui_actions(self):
        from backend.services.copilot_service import query_disaster_copilot, retrieve_imd_knowledge
        rag = retrieve_imd_knowledge("What is IMD Red Alert rainfall threshold?", top_k=2)
        self.assertTrue(len(rag["matches"]) >= 1)
        self.assertIn("204.4", rag["matches"][0])

        res = query_disaster_copilot("Zoom into Andhra Pradesh map and show river risk")
        self.assertEqual(res["intent"], "map_zoom")
        self.assertTrue(any(a["type"] == "FLY_TO_REGION" for a in res["ui_actions"]))
        self.assertIn("spoken_summary", res)

    def test_officer_in_the_loop_approval_and_sensors(self):
        from fastapi.testclient import TestClient
        from backend.main import app
        from backend.services.copilot_service import query_disaster_copilot

        res = query_disaster_copilot("Simulate 1.8x rain and optimize shelters in Kakinada", rainfall_multiplier=1.8, storm_surge_m=2.5)
        self.assertIsNotNone(res.get("pending_approval"))
        self.assertEqual(res["pending_approval"]["prompt"], "Shall I proceed?")
        self.assertTrue(len(res["pending_approval"]["ui_actions_on_confirm"]) >= 1)

        client = TestClient(app)
        status_body = client.get("/api/automation/status").json()
        self.assertIn("sensors", status_body["watcher"])
        self.assertEqual(status_body["watcher"]["sensors"]["open_meteo"], "active")


if __name__ == "__main__":
    unittest.main()
