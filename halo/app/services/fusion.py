"""RiskFusionEngine — always-local fusion of text, voice, and escalation signals.

Combines per-utterance scam-intent scores, sticky synthetic-voice evidence,
and an escalation trend into one trust score (100 = fully trusted, 0 = scam),
banded into SAFE (>= 70), CAUTION (>= 40), DANGER (< 40), with a per-signal
breakdown and plain-language advice.
"""
from __future__ import annotations

from ..models.schemas import (
    FusionResult,
    RiskLevel,
    SignalBreakdown,
    Speaker,
    TextAnalysis,
)

LEVEL_RANK: dict[RiskLevel, int] = {
    RiskLevel.SAFE: 0,
    RiskLevel.CAUTION: 1,
    RiskLevel.DANGER: 2,
}

_CATEGORY_ADVICE: dict[str, str] = {
    "credentials": "Never share OTPs, PINs, or passwords on a call — your real bank will never ask.",
    "payment_rails": "No legitimate organization takes payment in gift cards, wire transfers, or crypto.",
    "impersonation": "Verify who this really is: hang up and call the person or institution back on a number you already trust.",
    "secrecy": "Secrecy demands are a hallmark of scams — talk to someone you trust before doing anything.",
    "threats": "Threats of arrest or account closure over the phone are scam pressure tactics.",
    "urgency": "Pressure is the weapon. Real institutions never demand action 'right now'.",
    "too_good": "If it sounds too good to be true, it is. Do not pay anything to 'claim' a prize.",
}
_CATEGORY_PRIORITY: tuple[str, ...] = (
    "credentials", "payment_rails", "impersonation", "secrecy", "threats", "urgency", "too_good",
)


class RiskFusionEngine:
    """Fuses per-signal risks into a session trust score. Stateless and fully local."""

    TEXT_WEIGHT: float = 0.65
    VOICE_WEIGHT: float = 0.25
    ESCALATION_WEIGHT: float = 0.10
    SAFE_THRESHOLD: int = 70      # trust >= 70 -> SAFE
    CAUTION_THRESHOLD: int = 40   # trust >= 40 -> CAUTION, below -> DANGER
    CALLER_WEIGHT: float = 1.0
    USER_WEIGHT: float = 0.4
    PEAK_FACTOR_CALLER: float = 0.85
    PEAK_FACTOR_USER: float = 0.5
    DAMPING: float = 0.5

    def fuse(
        self,
        entries: list[tuple[Speaker, TextAnalysis]],
        voice_scores: list[float],
    ) -> FusionResult:
        """Compute the fused trust score for a session.

        Args:
            entries: Ordered (speaker, text_analysis) pairs for every utterance.
            voice_scores: All non-null synthetic-voice scores observed so far.

        Returns:
            FusionResult with trust score, level, breakdown, and advice.
        """
        text_risk = self._text_risk(entries)
        voice_risk = max(voice_scores) if voice_scores else None  # sticky: once heard, remembered
        escalation = self._escalation(entries)

        active = self.TEXT_WEIGHT + self.ESCALATION_WEIGHT
        weighted = self.TEXT_WEIGHT * text_risk + self.ESCALATION_WEIGHT * escalation
        if voice_risk is not None:
            active += self.VOICE_WEIGHT
            weighted += self.VOICE_WEIGHT * voice_risk
        combined = weighted / active if active > 0 else 0.0

        trust = max(0, min(100, round(100 * (1.0 - combined))))
        level = self._level(trust)
        breakdown = self._breakdown(text_risk, voice_risk, escalation, weighted)
        top = self._top_categories(entries)
        return FusionResult(
            trust_score=trust,
            level=level,
            breakdown=breakdown,
            advice=self._advice(level, top),
            top_categories=top,
        )

    def _text_risk(self, entries: list[tuple[Speaker, TextAnalysis]]) -> float:
        """Cumulative session text risk: probabilistic-OR of damped scores, floored by the peak.

        The OR term makes risk escalate over consecutive suspicious utterances;
        the peak term ensures one blatant utterance (e.g. an OTP demand) cannot
        be diluted by harmless small talk around it.
        """
        survival = 1.0
        peak = 0.0
        for speaker, analysis in entries:
            is_caller = speaker == Speaker.CALLER
            w = self.CALLER_WEIGHT if is_caller else self.USER_WEIGHT
            survival *= 1.0 - self.DAMPING * w * analysis.score
            pf = self.PEAK_FACTOR_CALLER if is_caller else self.PEAK_FACTOR_USER
            peak = max(peak, analysis.score * pf)
        return max(1.0 - survival, peak)

    def _escalation(self, entries: list[tuple[Speaker, TextAnalysis]]) -> float:
        """Trend signal: how much the caller's recent scores exceed their baseline."""
        caller_scores = [a.score for s, a in entries if s == Speaker.CALLER]
        if len(caller_scores) < 3:
            return 0.0
        recent = sum(caller_scores[-2:]) / 2.0
        baseline = sum(caller_scores[:-2]) / len(caller_scores[:-2])
        return max(0.0, min(1.0, recent - baseline))

    def _level(self, trust: int) -> RiskLevel:
        """Map a trust score to its band."""
        if trust >= self.SAFE_THRESHOLD:
            return RiskLevel.SAFE
        if trust >= self.CAUTION_THRESHOLD:
            return RiskLevel.CAUTION
        return RiskLevel.DANGER

    def _breakdown(
        self, text: float, voice: float | None, escalation: float, weighted_total: float,
    ) -> list[SignalBreakdown]:
        """Per-signal contribution report for the UI."""
        total = weighted_total or 1.0

        def contrib(value: float | None, weight: float) -> float:
            if value is None:
                return 0.0
            return round(weight * value / total, 3) if weighted_total > 0 else 0.0

        return [
            SignalBreakdown(name="transcript_scam_intent", value=round(text, 3),
                            weight=self.TEXT_WEIGHT, contribution=contrib(text, self.TEXT_WEIGHT)),
            SignalBreakdown(name="synthetic_voice", value=None if voice is None else round(voice, 3),
                            weight=self.VOICE_WEIGHT, contribution=contrib(voice, self.VOICE_WEIGHT)),
            SignalBreakdown(name="escalation_trend", value=round(escalation, 3),
                            weight=self.ESCALATION_WEIGHT,
                            contribution=contrib(escalation, self.ESCALATION_WEIGHT)),
        ]

    def _top_categories(self, entries: list[tuple[Speaker, TextAnalysis]]) -> list[str]:
        """Categories ranked by total matched weight across the session."""
        totals: dict[str, float] = {}
        for _, analysis in entries:
            for hit in analysis.hits:
                totals[hit.category] = totals.get(hit.category, 0.0) + hit.weight
            if not analysis.hits:  # LLM mode may return categories without rule hits
                for cat in analysis.categories:
                    totals[cat] = totals.get(cat, 0.0) + analysis.score * 0.2
        return sorted(totals, key=lambda c: totals[c], reverse=True)[:3]

    def _advice(self, level: RiskLevel, top_categories: list[str]) -> str:
        """Plain-language guidance for the person on the call."""
        category_tip = ""
        for cat in _CATEGORY_PRIORITY:
            if cat in top_categories:
                category_tip = _CATEGORY_ADVICE[cat]
                break
        if level == RiskLevel.DANGER:
            base = "Hang up now and call your bank or family member back on their official number."
            return f"{base} {category_tip}".strip()
        if level == RiskLevel.CAUTION:
            base = "Slow down — verify this caller through an official channel before doing anything."
            return f"{base} {category_tip}".strip()
        return "No strong scam signals so far. Stay alert: never share codes or pay with gift cards."
