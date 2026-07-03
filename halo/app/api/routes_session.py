"""Session lifecycle and live utterance ingestion endpoints."""
from __future__ import annotations

import base64
import binascii

from fastapi import APIRouter, Depends, HTTPException

from ..models.schemas import (
    SessionCreateResponse,
    SessionState,
    UtteranceIn,
    UtteranceResponse,
)
from ..services.session_manager import SessionManager
from .deps import get_session_manager

router = APIRouter(tags=["session"])


@router.post("/session", response_model=SessionCreateResponse, status_code=201)
def create_session(
    manager: SessionManager = Depends(get_session_manager),
) -> SessionCreateResponse:
    """Start a new call-analysis session."""
    session = manager.create()
    return SessionCreateResponse(session_id=session.id, created_at=session.created_at)


@router.get("/session/{session_id}", response_model=SessionState)
def get_session(
    session_id: str,
    manager: SessionManager = Depends(get_session_manager),
) -> SessionState:
    """Snapshot of a session: trust trajectory, alert history, utterance count."""
    session = manager.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Unknown session id")
    return session.to_state()


@router.post("/session/{session_id}/utterance", response_model=UtteranceResponse)
async def add_utterance(
    session_id: str,
    payload: UtteranceIn,
    manager: SessionManager = Depends(get_session_manager),
) -> UtteranceResponse:
    """Ingest one utterance (text + optional base64 WAV) and return the updated risk picture."""
    session = manager.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Unknown session id")

    wav_bytes: bytes | None = None
    if payload.audio_b64:
        try:
            wav_bytes = base64.b64decode(payload.audio_b64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise HTTPException(status_code=400, detail=f"Invalid base64 audio: {exc}") from exc

    return await manager.add_utterance(
        session, speaker=payload.speaker, text=payload.text, wav_bytes=wav_bytes,
    )
