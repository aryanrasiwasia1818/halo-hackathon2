"""AnalysisSession model and SessionManager — the live-call pipeline orchestrator."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

from ..models.schemas import (
    Alert,
    FusionResult,
    RiskLevel,
    SessionState,
    Speaker,
    TextAnalysis,
    UtteranceRecord,
    UtteranceResponse,
    VoiceAnalysis,
)
from ..providers.base import ScamIntentClassifier, SyntheticVoiceDetector
from .fusion import LEVEL_RANK, RiskFusionEngine


def _now_iso() -> str:
    """Current UTC timestamp in ISO-8601."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class AnalysisSession:
    """State of one monitored call: utterance history, trust trajectory, fired alerts."""

    id: str
    created_at: str
    records: list[UtteranceRecord] = field(default_factory=list)
    voice_scores: list[float] = field(default_factory=list)
    alerts: list[Alert] = field(default_factory=list)
    trust_history: list[int] = field(default_factory=list)
    last_fusion: FusionResult | None = None
    last_level: RiskLevel = RiskLevel.SAFE

    @property
    def trust_score(self) -> int:
        """Current trust score (100 before any utterance arrives)."""
        return self.last_fusion.trust_score if self.last_fusion else 100

    def to_state(self) -> SessionState:
        """Serializable snapshot for the API."""
        return SessionState(
            session_id=self.id,
            created_at=self.created_at,
            trust_score=self.trust_score,
            level=self.last_fusion.level if self.last_fusion else RiskLevel.SAFE,
            utterance_count=len(self.records),
            trust_history=list(self.trust_history),
            alerts=list(self.alerts),
        )


class SessionManager:
    """Creates sessions and runs each utterance through the full detection pipeline."""

    def __init__(
        self,
        classifier: ScamIntentClassifier,
        detector: SyntheticVoiceDetector,
        fusion: RiskFusionEngine,
    ) -> None:
        self._classifier = classifier
        self._detector = detector
        self._fusion = fusion
        self._sessions: dict[str, AnalysisSession] = {}

    def create(self) -> AnalysisSession:
        """Create and register a fresh session."""
        session = AnalysisSession(id=uuid.uuid4().hex[:12], created_at=_now_iso())
        self._sessions[session.id] = session
        return session

    def get(self, session_id: str) -> AnalysisSession | None:
        """Look up a session by id."""
        return self._sessions.get(session_id)

    async def add_utterance(
        self,
        session: AnalysisSession,
        speaker: Speaker,
        text: str,
        wav_bytes: bytes | None = None,
        voice_override: float | None = None,
        voice_note: str = "",
    ) -> UtteranceResponse:
        """Run one utterance through classify -> voice-detect -> fuse -> alert.

        Args:
            session: The target session.
            speaker: Who spoke ('caller' or 'user').
            text: Transcript text of the utterance.
            wav_bytes: Optional WAV audio chunk to run through the voice detector.
            voice_override: Scripted demo-only simulated detector reading (0-1);
                used by demo scenarios because they ship text-only (Halo never
                generates synthetic audio).
            voice_note: Label explaining a simulated reading.

        Returns:
            UtteranceResponse with the record, fused trust score, and any new alert.
        """
        text_analysis: TextAnalysis = await self._classifier.classify(text)

        voice_analysis: VoiceAnalysis | None = None
        if voice_override is not None:
            voice_analysis = VoiceAnalysis(
                score=voice_override,
                grade="simulated",
                reason=voice_note or "Simulated detector reading (scripted demo — no real audio).",
                features={},
                provider="demo-simulation",
            )
        elif wav_bytes is not None:
            voice_analysis = await self._detector.analyze(wav_bytes)

        if voice_analysis is not None and voice_analysis.score is not None:
            session.voice_scores.append(voice_analysis.score)

        record = UtteranceRecord(
            index=len(session.records),
            speaker=speaker,
            text=text,
            text_analysis=text_analysis,
            voice_analysis=voice_analysis,
        )
        session.records.append(record)

        entries = [(r.speaker, r.text_analysis) for r in session.records]
        fusion = self._fusion.fuse(entries, session.voice_scores)
        session.last_fusion = fusion
        session.trust_history.append(fusion.trust_score)

        alert = self._maybe_alert(session, fusion, record.index)
        return UtteranceResponse(
            session_id=session.id, utterance=record, fusion=fusion, alert=alert,
        )

    def _maybe_alert(
        self, session: AnalysisSession, fusion: FusionResult, utterance_index: int,
    ) -> Alert | None:
        """Fire an alert whenever the risk level gets WORSE than before."""
        alert: Alert | None = None
        if LEVEL_RANK[fusion.level] > LEVEL_RANK[session.last_level]:
            titles = {
                RiskLevel.CAUTION: "Caution: scam signals detected",
                RiskLevel.DANGER: "DANGER: likely scam call",
            }
            alert = Alert(
                id=uuid.uuid4().hex[:8],
                level=fusion.level,
                title=titles.get(fusion.level, "Alert"),
                message=fusion.advice,
                utterance_index=utterance_index,
                created_at=_now_iso(),
            )
            session.alerts.append(alert)
        session.last_level = fusion.level
        return alert
