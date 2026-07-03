"""Scripted demo-call endpoints (scenarios + step player)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ..models.schemas import DemoScenario, DemoStepRequest, DemoStepResponse
from ..services.demo_player import DemoCallPlayer
from .deps import get_demo_player

router = APIRouter(tags=["demo"])


@router.get("/demo/scenarios", response_model=list[DemoScenario])
def list_scenarios(player: DemoCallPlayer = Depends(get_demo_player)) -> list[DemoScenario]:
    """List the scripted demo calls (scam + benign) with per-utterance timing."""
    return player.scenarios()


@router.post("/demo/{scenario_id}/step", response_model=DemoStepResponse)
async def demo_step(
    scenario_id: str,
    payload: DemoStepRequest | None = None,
    player: DemoCallPlayer = Depends(get_demo_player),
) -> DemoStepResponse:
    """Advance a demo call one utterance through the real detection pipeline.

    Send no body (or ``{"session_id": null}``) to start a fresh run; then pass
    back the returned ``session_id`` on each subsequent step.
    """
    if player.get_scenario(scenario_id) is None:
        raise HTTPException(status_code=404, detail="Unknown demo scenario")
    session_id = payload.session_id if payload else None
    result = await player.step(scenario_id, session_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Unknown session id for this demo")
    return result
