"""Abstract base classes for Halo's pluggable detection providers."""
from __future__ import annotations

from abc import ABC, abstractmethod

from ..models.schemas import TextAnalysis, VoiceAnalysis


class ScamIntentClassifier(ABC):
    """Scores transcript text 0-1 for scam intent, with reasons."""

    mode: str = "unknown"

    @abstractmethod
    async def classify(self, text: str) -> TextAnalysis:
        """Classify one utterance of transcript text.

        Args:
            text: The raw utterance text.

        Returns:
            A TextAnalysis with score, categories, reasons, and matched hits.
        """


class SyntheticVoiceDetector(ABC):
    """Scores an audio chunk 0-1 for likelihood of being synthetic speech."""

    mode: str = "unknown"

    @abstractmethod
    async def analyze(self, wav_bytes: bytes | None) -> VoiceAnalysis:
        """Analyze a WAV audio chunk.

        Args:
            wav_bytes: Raw WAV file bytes, or None when no audio was supplied.

        Returns:
            A VoiceAnalysis; ``score`` is None when audio is missing/unparseable
            so text-only sessions keep working.
        """
