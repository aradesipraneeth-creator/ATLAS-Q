"""Performance verification for ATLAS-Q Phase-2.

Checks:
  - R1 refresh runtime < 60 seconds
  - R2 24h flood simulation runtime < 120 seconds
"""

from __future__ import annotations

import json
import sys
import time

from backend import r1_nowcast, r2_flood


def main() -> int:
    t0 = time.perf_counter()
    r1 = r1_nowcast.get_nowcast(force_refresh=True)
    r1_s = round(time.perf_counter() - t0, 4)

    t1 = time.perf_counter()
    r2 = r2_flood.simulate_flood(rain_mm=150.0)
    r2_s = round(time.perf_counter() - t1, 4)

    report = {
        "r1_refresh_seconds": r1_s,
        "r1_model_latency_ms": r1["model_latency_ms"],
        "r1_source": r1["source"],
        "r1_pass_under_60s": r1_s < 60.0,
        "r2_flood_seconds": r2_s,
        "r2_reported_ms": r2["runtime_ms"],
        "r2_iou": r2["iou_vs_past_event"],
        "r2_pass_under_120s": r2_s < 120.0,
    }
    print(json.dumps(report, indent=2))
    return 0 if (report["r1_pass_under_60s"] and report["r2_pass_under_120s"]) else 1


if __name__ == "__main__":
    sys.exit(main())
