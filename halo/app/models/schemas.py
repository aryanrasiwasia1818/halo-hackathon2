"""Pydantic v2 schemas shared across Halo's API, services, and providers."""
from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class Speaker(str, Enum):
    """Who is talking in a call utterance."""

    CALLER = "caller"
    USER = "user"


class RiskLevel(str, Enum):
    """Trust-score bands. SAFE >= 70, CAUTION >= 40, DANGER < 40."""

    SAFE = "SAFE"
    CAUTION = "CAUTION"
    DANGER = "DANGER"


class SignalHit(BaseModel):
    """A single matched scam signal in a piece of transcript text."""

    phrase: str = Field(description="The exact text that matched.")
    category: str = Field(description="Signal category, e.g. 'urgency' or 'payment_rails'.")
    weight: float = Field(ge=0.0, le=1.0, description="Rule weight contributing to the score.")
    description: str = Field(default="", description="Human-readable explanation of the rule.")


class TextAnalysis(BaseModel):
    """Scam-intent classification result for one utterance."""

    score: float = Field(ge=0.0, le=1.0, description="Scam likelihood 0 (benign) to 1 (scam).")
    categories: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)
    hits: list[SignalHit] = Field(default_factory=list)
    degraded: bool = Field(default=False, description="True if the real provider failed and a fallback was used.")
    provider: str = Field(default="mock-rules")


class VoiceAnalysis(BaseModel):
    """Synthetic-voice detection result for one audio chunk."""

    score: Optional[float] = Field(
        default=None, ge=0.0, le=1.0,
        description="Synthetic likelihood 0 (human) to 1 (synthetic); null when no usable audio.",
    )
    grade: str = Field(default="none", description="'heuristic', 'external', 'simulated', or 'none'.")
    reason: str = Field(default="")
    features: dict[str, float] = Field(default_factory=dict)
    degraded: bool = Field(default=False)
    provider: str = Field(default="mock-heuristic")


class SignalBreakdown(BaseModel):
    """One fused signal's contribution to the overall risk."""

    name: str
    value: Optional[float] = Field(default=None, description="Signal risk 0-1; null if unavailable.")
    weight: float
    contribution: float = Field(description="Weighted share of the combined risk, 0-1.")


class FusionResult(BaseModel):
    """Output of the RiskFusionEngine for a session."""

    trust_score: int = Field(ge=0, le=100, description="100 = fully trusted, 0 = certain scam.")
    level: RiskLevel
    breakdown: list[SignalBreakdown] = Field(default_factory=list)
    advice: str = Field(default="")
    top_categories: list[str] = Field(default_factory=list)


class Alert(BaseModel):
    """A fired alert (level got worse) in a session."""

    id: str
    level: RiskLevel
    title: str
    message: str
    utterance_index: int
    created_at: str


class UtteranceIn(BaseModel):
    """Request body for posting one utterance into a session."""

    speaker: Speaker
    text: str = Field(min_length=1, max_length=5000)
    audio_b64: Optional[str] = Field(
        default=None, description="Optional base64-encoded WAV chunk for voice analysis."
    )


class UtteranceRecord(BaseModel):
    """A processed utterance stored in the session history."""

    index: int
    speaker: Speaker
    text: str
    text_analysis: TextAnalysis
    voice_analysis: Optional[VoiceAnalysis] = None


class UtteranceResponse(BaseModel):
    """Full pipeline result after ingesting one utterance."""

    session_id: str
    utterance: UtteranceRecord
    fusion: FusionResult
    alert: Optional[Alert] = None


class SessionCreateResponse(BaseModel):
    """Response for POST /api/session."""

    session_id: str
    created_at: str
    trust_score: int = 100
    level: RiskLevel = RiskLevel.SAFE


class SessionState(BaseModel):
    """Snapshot of an analysis session."""

    session_id: str
    created_at: str
    trust_score: int
    level: RiskLevel
    utterance_count: int
    trust_history: list[int] = Field(default_factory=list)
    alerts: list[Alert] = Field(default_factory=list)


class DemoUtterance(BaseModel):
    """One scripted line of a demo call. Text only — no audio is generated."""

    speaker: Speaker
    text: str
    delay_ms: int = Field(default=2500, description="Suggested pause before the NEXT line plays.")
    voice_sim: Optional[float] = Field(
        default=None, ge=0.0, le=1.0,
        description="Scripted, clearly-labeled SIMULATED voice-detector reading for the demo "
                    "(no synthetic audio exists or is created).",
    )
    note: str = Field(default="")


class DemoScenario(BaseModel):
    """A scripted demo call with per-utterance timing."""

    id: str
    title: str
    description: str
    expected_outcome: str
    script: list[DemoUtterance]


class DemoStepRequest(BaseModel):
    """Request body for advancing a demo one utterance."""

    session_id: Optional[str] = Field(
        default=None, description="Omit on the first step to start a fresh session."
    )


class DemoStepResponse(BaseModel):
    """Result of advancing a demo call one utterance through the real pipeline."""

    scenario_id: str
    session_id: str
    index: int
    total: int
    done: bool
    utterance: Optional[DemoUtterance] = None
    result: Optional[UtteranceResponse] = None


class AudioAnalysisResponse(BaseModel):
    """Response for the one-shot WAV analysis endpoint."""

    voice: VoiceAnalysis
    verdict: str
    disclaimer: str


class HealthResponse(BaseModel):
    """Response for GET /api/health."""

    status: str
    app: str
    version: str
    modes: dict[str, str]
