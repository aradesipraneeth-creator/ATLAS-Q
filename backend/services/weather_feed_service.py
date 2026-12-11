"""
ATLAS-Q Open-Source Live Telemetry Connector
Connects to free, keyless open APIs:
  1. Open-Meteo Forecast & Marine API (hourly temp, humidity, pressure, wind, precip, CAPE, wave height)
     for all 16 Andhra Pradesh pilot coordinates.
  2. RainViewer Open Weather Radar API for live radar tile timestamp URLs.
Enforces a strict 0.5s timeout with automatic fallback to deterministic baselines.
"""

from __future__ import annotations
import asyncio
import json
import urllib.request
from datetime import datetime, timezone
from typing import Any, Dict, List

from backend.services.ap_pilot_data import AP_DISTRICTS

HTTP_TIMEOUT_SEC = 0.5


def _fetch_json_sync(url: str, timeout: float = HTTP_TIMEOUT_SEC) -> Dict[str, Any]:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "ATLAS-Q-Disaster-Intelligence/3.0"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        if resp.status != 200:
            raise RuntimeError(f"HTTP {resp.status} from {url}")
        return json.loads(resp.read().decode("utf-8"))


def _build_open_meteo_urls() -> tuple[str, str]:
    lats = ",".join(str(d["lat"]) for d in AP_DISTRICTS)
    lons = ",".join(str(d["lon"]) for d in AP_DISTRICTS)
    forecast_url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={lats}&longitude={lons}"
        "&hourly=temperature_2m,relative_humidity_2m,surface_pressure,"
        "wind_speed_10m,precipitation,cape"
        "&forecast_days=1&timezone=UTC"
    )
    coastal = [d for d in AP_DISTRICTS if d.get("coastal")]
    c_lats = ",".join(str(d["lat"]) for d in coastal)
    c_lons = ",".join(str(d["lon"]) for d in coastal)
    marine_url = (
        "https://marine-api.open-meteo.com/v1/marine"
        f"?latitude={c_lats}&longitude={c_lons}"
        "&hourly=wave_height&forecast_days=1&timezone=UTC"
    )
    return forecast_url, marine_url


def fetch_ap_open_meteo_telemetry() -> Dict[str, Any]:
    """
    Fetches live hourly Open-Meteo Forecast + Marine telemetry for the 16 AP pilot districts.
    Falls back cleanly to deterministic AP baseline metrics if offline or >0.5s.
    """
    now_iso = datetime.now(timezone.utc).isoformat()
    forecast_url, marine_url = _build_open_meteo_urls()
    coastal_ids = [d["id"] for d in AP_DISTRICTS if d.get("coastal")]

    try:
        raw_forecast = _fetch_json_sync(forecast_url, timeout=HTTP_TIMEOUT_SEC)
        forecast_list = raw_forecast if isinstance(raw_forecast, list) else [raw_forecast]

        marine_waves: Dict[str, float] = {}
        try:
            raw_marine = _fetch_json_sync(marine_url, timeout=HTTP_TIMEOUT_SEC)
            marine_list = raw_marine if isinstance(raw_marine, list) else [raw_marine]
            for cid, m_item in zip(coastal_ids, marine_list):
                waves = m_item.get("hourly", {}).get("wave_height", [])
                if waves and waves[0] is not None:
                    marine_waves[cid] = round(float(waves[0]), 2)
        except Exception:
            pass

        stations: List[Dict[str, Any]] = []
        for idx, d in enumerate(AP_DISTRICTS):
            item = forecast_list[idx] if idx < len(forecast_list) else {}
            hourly = item.get("hourly", {})
            stations.append({
                "district_id": d["id"],
                "name": d["name"],
                "lat": d["lat"],
                "lon": d["lon"],
                "coastal": d["coastal"],
                "temp_c": round(float((hourly.get("temperature_2m") or [d["base_temp_c"]])[0] or d["base_temp_c"]), 1),
                "humidity_pct": round(float((hourly.get("relative_humidity_2m") or [d["base_humidity_pct"]])[0] or d["base_humidity_pct"]), 1),
                "pressure_hpa": round(float((hourly.get("surface_pressure") or [d["base_pressure_hpa"]])[0] or d["base_pressure_hpa"]), 1),
                "wind_kmh": round(float((hourly.get("wind_speed_10m") or [d["base_wind_kmh"]])[0] or d["base_wind_kmh"]), 1),
                "precip_mm": round(float((hourly.get("precipitation") or [d["base_rain_mm_hr"]])[0] or 0.0), 1),
                "cape_j_kg": round(float((hourly.get("cape") or [2400.0])[0] or 2400.0), 1),
                "wave_height_m": marine_waves.get(d["id"], 1.8 if d["coastal"] else None),
            })

        return {
            "provider": "Open-Meteo Forecast & Marine API",
            "provenance": "REAL",
            "status": "ONLINE",
            "retrieved_at_utc": now_iso,
            "station_count": len(stations),
            "stations": stations,
        }
    except Exception as exc:
        fallback_stations = [
            {
                "district_id": d["id"],
                "name": d["name"],
                "lat": d["lat"],
                "lon": d["lon"],
                "coastal": d["coastal"],
                "temp_c": d["base_temp_c"],
                "humidity_pct": d["base_humidity_pct"],
                "pressure_hpa": d["base_pressure_hpa"],
                "wind_kmh": d["base_wind_kmh"],
                "precip_mm": d["base_rain_mm_hr"],
                "cape_j_kg": 2650.0,
                "wave_height_m": 2.1 if d["coastal"] else None,
            }
            for d in AP_DISTRICTS
        ]
        return {
            "provider": "Open-Meteo Forecast & Marine API (Offline Replay Fallback)",
            "provenance": "SIMULATED",
            "status": "FALLBACK",
            "fallback_reason": str(exc),
            "retrieved_at_utc": now_iso,
            "station_count": len(fallback_stations),
            "stations": fallback_stations,
        }


def fetch_rainviewer_radar_metadata() -> Dict[str, Any]:
    """
    Fetches the latest live RainViewer radar tile template URL with a strict 0.5s timeout.
    """
    now_iso = datetime.now(timezone.utc).isoformat()
    url = "https://api.rainviewer.com/public/weather-maps.json"
    try:
        data = _fetch_json_sync(url, timeout=HTTP_TIMEOUT_SEC)
        host = data.get("host", "https://tilecache.rainviewer.com")
        past = data.get("radar", {}).get("past", [])
        latest = past[-1] if past else None
        if not latest or "path" not in latest:
            raise ValueError("No radar frames returned by RainViewer")
        tile_url = f"{host}{latest['path']}/256/{{z}}/{{x}}/{{y}}/2/1_1.png"
        return {
            "provider": "RainViewer Open Weather Radar API",
            "provenance": "REAL",
            "status": "ONLINE",
            "frame_timestamp": latest.get("time"),
            "tile_url_template": tile_url,
            "retrieved_at_utc": now_iso,
        }
    except Exception as exc:
        return {
            "provider": "RainViewer Open Weather Radar API (Offline Fallback)",
            "provenance": "SIMULATED",
            "status": "FALLBACK",
            "fallback_reason": str(exc),
            "frame_timestamp": None,
            "tile_url_template": None,
            "retrieved_at_utc": now_iso,
        }


async def fetch_live_telemetry_bundle() -> Dict[str, Any]:
    """Asynchronously fetches Open-Meteo + RainViewer telemetry in parallel with 0.5s timeouts."""
    open_meteo, rainviewer = await asyncio.gather(
        asyncio.to_thread(fetch_ap_open_meteo_telemetry),
        asyncio.to_thread(fetch_rainviewer_radar_metadata),
    )
    overall_provenance = "REAL" if open_meteo["provenance"] == "REAL" else "SIMULATED"
    return {
        "provenance": overall_provenance,
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "open_meteo": open_meteo,
        "rainviewer": rainviewer,
    }


def fetch_live_telemetry_bundle_sync() -> Dict[str, Any]:
    """Synchronous wrapper for contexts without a running event loop."""
    open_meteo = fetch_ap_open_meteo_telemetry()
    rainviewer = fetch_rainviewer_radar_metadata()
    overall_provenance = "REAL" if open_meteo["provenance"] == "REAL" else "SIMULATED"
    return {
        "provenance": overall_provenance,
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "open_meteo": open_meteo,
        "rainviewer": rainviewer,
    }
