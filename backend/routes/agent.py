"""
ATLAS-Q Voice-to-Action Agent API Router
"""

from fastapi import APIRouter, Body
from backend.services.voice_agent_service import VoiceCommandRequest, execute_voice_command

router = APIRouter(prefix="/api/agent", tags=["Voice-to-Action Agent"])


@router.post("/voice-command")
async def handle_voice_command(payload: VoiceCommandRequest = Body(...)):
    """
    Processes a spoken or text command into structured UI actions, executes
    backend AI/simulation tools, and returns a grounded briefing + spoken summary.
    """
    return await execute_voice_command(payload.transcript)
