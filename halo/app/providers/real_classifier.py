"""LLM-backed scam-intent classifier (real mode, requires OPENAI_API_KEY).

Calls the OpenAI chat-completions API asking for strict JSON
``{"score": float, "categories": [...], "reasons": [...]}``.
Rule hits from the mock classifier are still attached so the UI can
highlight matched phrases. Any failure falls back to the mock classifier
with ``degraded: true``.
"""
from __future__ import annotations

import json
import logging

import httpx

from ..config import Settings
from ..models.schemas import TextAnalysis
from .base import ScamIntentClassifier
from .mock_classifier import MockRuleClassifier

logger = logging.getLogger("halo.providers")

_SYSTEM_PROMPT = (
    "You are a phone-scam detection classifier protecting vulnerable people. "
    "Given ONE utterance from a live phone call, score how likely it is part of a scam. "
    "Consider: urgency pressure, gift card/wire/crypto payment demands, impersonation "
    "(IRS, bank security, family member, tech support, police), secrecy demands, "
    "OTP/credential requests, threats (arrest, account closure), too-good-to-be-true offers. "
    'Respond with STRICT JSON only: {"score": <float 0..1>, '
    '"categories": [<strings>], "reasons": [<short strings>]}.'
)


class RealLLMClassifier(ScamIntentClassifier):
    """Scam-intent classifier backed by an OpenAI chat model."""

    mode = "real"

    def __init__(self, settings: Settings, fallback: MockRuleClassifier | None = None) -> None:
        self._settings = settings
        self._fallback = fallback or MockRuleClassifier()

    async def classify(self, text: str) -> TextAnalysis:
        """Classify via the LLM; degrade gracefully to rules on any error."""
        rule_result = await self._fallback.classify(text)
        try:
            llm = await self._call_llm(text)
            score = max(0.0, min(1.0, float(llm.get("score", 0.0))))
            # Keep the rule score as a floor so a flaky LLM never hides blatant signals.
            score = max(score, rule_result.score * 0.9)
            categories = [str(c) for c in llm.get("categories", [])][:8]
            reasons = [str(r) for r in llm.get("reasons", [])][:8]
            return TextAnalysis(
                score=round(score, 3),
                categories=categories or rule_result.categories,
                reasons=reasons or rule_result.reasons,
                hits=rule_result.hits,  # phrase highlighting still works in real mode
                degraded=False,
                provider=f"openai:{self._settings.openai_model}",
            )
        except Exception as exc:  # noqa: BLE001 — any failure must degrade, not crash a call
            logger.warning("LLM classifier failed (%s); falling back to rules.", exc)
            return rule_result.model_copy(update={
                "degraded": True,
                "provider": f"mock-rules (fallback after {type(exc).__name__})",
            })

    async def _call_llm(self, text: str) -> dict:
        """Perform the chat-completions request and parse strict JSON."""
        payload = {
            "model": self._settings.openai_model,
            "temperature": 0.0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": f"Utterance: {text!r}"},
            ],
        }
        headers = {"Authorization": f"Bearer {self._settings.openai_api_key}"}
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.post(
                f"{self._settings.openai_base_url}/chat/completions",
                json=payload, headers=headers,
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
        data = json.loads(content)
        if not isinstance(data, dict):
            raise ValueError("LLM did not return a JSON object")
        return data
