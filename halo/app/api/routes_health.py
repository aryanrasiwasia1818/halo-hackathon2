"""Health/status endpoint."""
from __future__ import annotations

from fastapi import APIRouter, Request

from ..models.schemas import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health(request: Request) -> HealthResponse:
    """Report service status and which provider modes (mock/real) are active."""
    state = request.app.state
    return HealthResponse(
        status="ok",
        app=state.settings.app_name,
        version=state.settings.version,
        modes={
            "scam_classifier": state.scam_classifier.mode,
            "voice_detector": state.voice_detector.mode,
        },
    )
