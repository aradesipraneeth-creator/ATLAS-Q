"""
ATLAS-Q Autonomous Watcher & Event-Driven Automation API Router
"""

from fastapi import APIRouter, Query
from backend.services.automation_service import get_watcher_status, run_autonomous_scan

router = APIRouter(prefix="/api/automation", tags=["Autonomous Automation"])


@router.get("/status")
def automation_status():
    """Returns current status of the 10-minute autonomous background watcher and recent alert drafts."""
    return {
        "status": "ok",
        "watcher": get_watcher_status(),
    }


@router.post("/trigger-scan")
@router.post("/scan-now")
async def trigger_autonomous_scan(
    rainfall_multiplier: float = Query(1.0, ge=0.5, le=5.0),
):
    """On-demand trigger for the autonomous 16-district watcher scan (for live demos & verification)."""
    result = await run_autonomous_scan(
        trigger_source="manual_demo_trigger",
        rainfall_multiplier=rainfall_multiplier,
    )
    return result
