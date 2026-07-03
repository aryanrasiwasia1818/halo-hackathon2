"""External synthetic-voice detector stub (real mode).

Wires a generic HTTP anti-spoofing endpoint via ``VOICE_DETECTOR_URL``.
In production this would be a trained model service (e.g. AASIST or RawNet2
behind an API). The endpoint contract is deliberately simple:

    POST <VOICE_DETECTOR_URL>  (body: audio/wav bytes)
    -> {"score": <float 0..1>, "reason": "<optional string>"}

Any failure falls back to the heuristic detector with ``degraded: true``.
"""
from __future__ import annotations

import logging

import httpx

from ..config import Settings
from ..models.schemas import VoiceAnalysis
from .base import SyntheticVoiceDetector
from .mock_voice import MockHeuristicDetector

logger = logging.getLogger("halo.providers")


class ExternalDetectorAPI(SyntheticVoiceDetector):
    """Synthetic-voice detector backed by an external anti-spoofing API."""

    mode = "real"

    def __init__(self, settings: Settings, fallback: MockHeuristicDetector | None = None) -> None:
        self._settings = settings
        self._fallback = fallback or MockHeuristicDetector()

    async def analyze(self, wav_bytes: bytes | None) -> VoiceAnalysis:
        """Send audio to the external detector; degrade to heuristics on any error."""
        if not wav_bytes:
            return await self._fallback.analyze(wav_bytes)
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    self._settings.voice_detector_url,
                    content=wav_bytes,
                    headers={"Content-Type": "audio/wav"},
                )
                resp.raise_for_status()
                data = resp.json()
            score = max(0.0, min(1.0, float(data["score"])))
            return VoiceAnalysis(
                score=round(score, 3),
                grade="external",
                reason=str(data.get("reason", "Score from external anti-spoofing model.")),
                features={},
                provider=f"external:{self._settings.voice_detector_url}",
            )
        except Exception as exc:  # noqa: BLE001 — degrade, never crash a live call
            logger.warning("External voice detector failed (%s); using heuristics.", exc)
            result = await self._fallback.analyze(wav_bytes)
            return result.model_copy(update={
                "degraded": True,
                "provider": f"mock-heuristic (fallback after {type(exc).__name__})",
            })
