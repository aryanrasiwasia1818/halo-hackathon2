"""Provider factory: pick Real implementations when keys/URLs are set, else Mocks."""
from __future__ import annotations

import logging

from ..config import Settings
from .base import ScamIntentClassifier, SyntheticVoiceDetector
from .external_voice import ExternalDetectorAPI
from .mock_classifier import MockRuleClassifier
from .mock_voice import MockHeuristicDetector
from .real_classifier import RealLLMClassifier

logger = logging.getLogger("halo.providers")


def build_scam_classifier(settings: Settings) -> ScamIntentClassifier:
    """Return the LLM classifier when OPENAI_API_KEY is set, else the rule engine."""
    if settings.has_openai:
        logger.info("Scam-intent classifier: REAL mode (OpenAI %s, rule fallback armed)",
                    settings.openai_model)
        return RealLLMClassifier(settings, fallback=MockRuleClassifier())
    logger.info("Scam-intent classifier: MOCK mode (offline weighted rules) — no API key needed")
    return MockRuleClassifier()


def build_voice_detector(settings: Settings) -> SyntheticVoiceDetector:
    """Return the external detector when VOICE_DETECTOR_URL is set, else heuristics."""
    if settings.has_voice_api:
        logger.info("Synthetic-voice detector: REAL mode (external API %s, heuristic fallback armed)",
                    settings.voice_detector_url)
        return ExternalDetectorAPI(settings, fallback=MockHeuristicDetector())
    logger.info("Synthetic-voice detector: MOCK mode (numpy heuristics) — no API key needed")
    return MockHeuristicDetector()
