"""Offline rule-based scam-intent classifier (mock mode).

Weighted signal rules over well-known scam patterns: urgency, payment rails,
impersonation, secrecy, credential/OTP requests, threats, too-good offers.
The score is a calibrated sum: score = 1 - exp(-K * total_weight), so several
weak signals or one strong cluster both push toward 1 without exceeding it.
Cumulative escalation across a session is handled by the RiskFusionEngine.
"""
from __future__ import annotations

import math
import re
from typing import NamedTuple, Pattern

from ..models.schemas import SignalHit, TextAnalysis
from .base import ScamIntentClassifier


class _Rule(NamedTuple):
    pattern: Pattern[str]
    category: str
    weight: float
    description: str


def _r(pattern: str, category: str, weight: float, description: str) -> _Rule:
    return _Rule(re.compile(pattern, re.IGNORECASE), category, weight, description)


#: Weighted signal rules. Weights are per-hit; a pattern counts at most once per utterance.
RULES: tuple[_Rule, ...] = (
    # --- urgency / pressure ---
    _r(r"right now", "urgency", 0.30, "Demands immediate action"),
    _r(r"immediately", "urgency", 0.30, "Demands immediate action"),
    _r(r"before it'?s too late", "urgency", 0.35, "Manufactured deadline pressure"),
    _r(r"act now", "urgency", 0.30, "Pressure to act without thinking"),
    _r(r"(there'?s )?no time", "urgency", 0.25, "Claims there is no time to verify"),
    _r(r"\burgent(ly)?\b", "urgency", 0.25, "Urgency framing"),
    _r(r"within (the next )?\d+ (minutes?|hours?)", "urgency", 0.30, "Artificial countdown"),
    _r(r"\bhurry\b", "urgency", 0.20, "Rushing the target"),
    # --- payment rails favored by scammers ---
    _r(r"gift ?cards?", "payment_rails", 0.45, "Gift cards are untraceable scam payment"),
    _r(r"wire (transfer|the money|it|me)", "payment_rails", 0.40, "Wire transfers are irreversible"),
    _r(r"\b(bitcoin|crypto(currency)?)\b", "payment_rails", 0.40, "Crypto payment demand"),
    _r(r"\bzelle\b", "payment_rails", 0.35, "Instant P2P transfer demand"),
    _r(r"western union|moneygram", "payment_rails", 0.40, "Untraceable money transfer service"),
    _r(r"prepaid (debit )?card", "payment_rails", 0.35, "Prepaid cards are untraceable"),
    _r(r"read (me |him |her |them )?the (codes?|numbers?)", "payment_rails", 0.45,
       "Asking to read card/redemption codes aloud"),
    _r(r"cash ?app|venmo", "payment_rails", 0.30, "Instant P2P transfer demand"),
    # --- impersonation claims ---
    _r(r"\bIRS\b", "impersonation", 0.35, "Claims to be the IRS"),
    _r(r"security department", "impersonation", 0.40, "Claims to be bank security"),
    _r(r"fraud (department|team|alert)", "impersonation", 0.35, "Claims to be a fraud team"),
    _r(r"your (grandson|granddaughter|nephew|niece|son|daughter)", "impersonation", 0.35,
       "Claims to be (with) a family member"),
    _r(r"tech(nical)? support", "impersonation", 0.30, "Tech-support impersonation"),
    _r(r"(microsoft|apple|amazon) (support|security)", "impersonation", 0.35, "Big-brand support impersonation"),
    _r(r"social security (administration|office)", "impersonation", 0.35, "Government agency impersonation"),
    _r(r"(federal|government) agent", "impersonation", 0.35, "Government agent impersonation"),
    _r(r"\b(officer|police department)\b", "impersonation", 0.20, "Law-enforcement framing"),
    _r(r"county jail", "impersonation", 0.25, "Jail/bail storyline"),
    _r(r"it'?s me\b", "impersonation", 0.15, "Vague identity claim ('it's me')"),
    # --- secrecy demands ---
    _r(r"don'?t tell (anyone|anybody|your|mom|dad|them)", "secrecy", 0.40, "Demands secrecy"),
    _r(r"keep (this|it) (a secret|between us|quiet)", "secrecy", 0.40, "Demands secrecy"),
    _r(r"promise me you won'?t", "secrecy", 0.30, "Extracting a secrecy promise"),
    _r(r"don'?t hang up", "secrecy", 0.30, "Preventing the target from verifying"),
    _r(r"don'?t call (anyone|anybody|the|your)", "secrecy", 0.30, "Blocking independent verification"),
    _r(r"tell no ?one", "secrecy", 0.40, "Demands secrecy"),
    # --- credential / OTP requests ---
    _r(r"\bOTP\b", "credentials", 0.50, "One-time passcode request — banks never ask"),
    _r(r"one[- ]?time (pass(word|code)|code)", "credentials", 0.50, "One-time passcode request"),
    _r(r"verification code", "credentials", 0.45, "Verification code request"),
    _r(r"security code", "credentials", 0.40, "Security code request"),
    _r(r"\bPIN( number)?\b", "credentials", 0.35, "PIN request"),
    _r(r"\bpassword\b", "credentials", 0.35, "Password request"),
    _r(r"social security number|\bSSN\b", "credentials", 0.45, "SSN harvesting"),
    _r(r"account number", "credentials", 0.30, "Account number harvesting"),
    _r(r"card number", "credentials", 0.35, "Card number harvesting"),
    _r(r"verify your (identity|account)", "credentials", 0.35, "Fake identity verification"),
    # --- threat language ---
    _r(r"\barrest(ed)?\b", "threats", 0.35, "Arrest threat/storyline"),
    _r(r"\bwarrant\b", "threats", 0.35, "Warrant threat"),
    _r(r"account (will be |is being |has been )?(closed|suspended|frozen|locked)", "threats", 0.35,
       "Account closure threat"),
    _r(r"lawsuit|legal action", "threats", 0.30, "Legal threat"),
    _r(r"\bbail\b", "threats", 0.30, "Bail-money storyline"),
    _r(r"\bdeport(ed|ation)?\b", "threats", 0.35, "Deportation threat"),
    _r(r"lose (all )?(your |the )?(money|savings|account)", "threats", 0.30, "Loss threat"),
    # --- too-good-to-be-true offers ---
    _r(r"you('ve| have) won", "too_good", 0.40, "Unexpected prize claim"),
    _r(r"free (prize|gift|money|vacation)", "too_good", 0.40, "Free prize bait"),
    _r(r"guaranteed (returns?|profits?|winnings?)", "too_good", 0.40, "Guaranteed-profit bait"),
    _r(r"double your money", "too_good", 0.45, "Unrealistic return promise"),
    _r(r"lottery|sweepstakes", "too_good", 0.35, "Lottery/sweepstakes bait"),
    _r(r"no risk", "too_good", 0.30, "'No risk' framing"),
    _r(r"claim your (prize|reward|winnings)", "too_good", 0.40, "Prize-claim bait"),
)

_CALIBRATION_K: float = 1.5
_MAX_SCORE: float = 0.99


class MockRuleClassifier(ScamIntentClassifier):
    """Deterministic, dependency-free classifier used when no LLM key is set."""

    mode = "mock"

    async def classify(self, text: str) -> TextAnalysis:
        """Score one utterance against the weighted rule set."""
        hits: list[SignalHit] = []
        for rule in RULES:
            match = rule.pattern.search(text)
            if match:
                hits.append(SignalHit(
                    phrase=match.group(0),
                    category=rule.category,
                    weight=rule.weight,
                    description=rule.description,
                ))
        total = sum(h.weight for h in hits)
        score = min(_MAX_SCORE, 1.0 - math.exp(-_CALIBRATION_K * total)) if hits else 0.0
        categories: list[str] = []
        for h in hits:
            if h.category not in categories:
                categories.append(h.category)
        reasons = [f'"{h.phrase}" — {h.description}' for h in hits]
        return TextAnalysis(
            score=round(score, 3),
            categories=categories,
            reasons=reasons,
            hits=hits,
            degraded=False,
            provider="mock-rules",
        )
