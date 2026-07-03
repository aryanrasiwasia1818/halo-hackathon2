"""One-shot audio analysis endpoint (voice-note / recording upload)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, UploadFile

from ..models.schemas import AudioAnalysisResponse
from ..providers.base import SyntheticVoiceDetector
from .deps import get_voice_detector

router = APIRouter(tags=["analyze"])

_DISCLAIMER = (
    "Heuristic-grade estimate, not forensic proof. A production deployment would use "
    "a trained anti-spoofing model (e.g. AASIST / RawNet2). Treat as one signal among many."
)


def _verdict(score: float | None) -> str:
    """Map a synthetic-likelihood score to a human verdict."""
    if score is None:
        return "inconclusive — audio missing or unreadable"
    if score >= 0.6:
        return "likely synthetic voice"
    if score >= 0.4:
        return "inconclusive"
    return "likely human voice"


@router.post("/analyze/audio", response_model=AudioAnalysisResponse)
async def analyze_audio(
    file: UploadFile = File(..., description="WAV audio file (PCM)"),
    detector: SyntheticVoiceDetector = Depends(get_voice_detector),
) -> AudioAnalysisResponse:
    """Analyze a single uploaded WAV file for synthetic-voice likelihood."""
    data = await file.read()
    voice = await detector.analyze(data)
    return AudioAnalysisResponse(
        voice=voice, verdict=_verdict(voice.score), disclaimer=_DISCLAIMER,
    )
