"""DemoCallPlayer — scripted demo calls replayed through the REAL detection pipeline.

Both scenarios are plain-text transcripts with per-utterance timing. No audio
is generated or cloned anywhere: the scam scenario carries scripted
``voice_sim`` values that stand in for what a voice detector would report on
a cloned voice, and they are labeled as SIMULATED end to end.
"""
from __future__ import annotations

from ..models.schemas import (
    DemoScenario,
    DemoStepResponse,
    DemoUtterance,
    Speaker,
)
from .session_manager import SessionManager

_C = Speaker.CALLER
_U = Speaker.USER


def _line(speaker: Speaker, text: str, delay_ms: int = 2500,
          voice_sim: float | None = None, note: str = "") -> DemoUtterance:
    return DemoUtterance(speaker=speaker, text=text, delay_ms=delay_ms,
                         voice_sim=voice_sim, note=note)


SCENARIOS: dict[str, DemoScenario] = {
    "grandparent_scam": DemoScenario(
        id="grandparent_scam",
        title="Grandparent scam (cloned voice)",
        description=(
            "A scammer using a cloned 'grandson' voice claims to be in jail and "
            "pressures Grandma into buying gift cards for bail. Scripted text "
            "transcript; voice readings are simulated and labeled as such."
        ),
        expected_outcome="Trust collapses to DANGER; full-screen alert fires.",
        script=[
            _line(_C, "Grandma? It's me. Please, something bad has happened and I need your help.",
                  2500, None, "Too little audio yet for a voice reading."),
            _line(_U, "Danny? Is that you? You sound different, sweetheart.", 2500),
            _line(_C, "I got into a car accident. I'm at the courthouse and I'm scared. "
                      "Please don't tell Mom and Dad.",
                  2800, 0.45, "Simulated voice reading: mild synthetic artifacts."),
            _line(_U, "Oh no, honey. What happened? What do you need?", 2300),
            _line(_C, "There's a lawyer here. He says if I don't pay $2,000 bail immediately, "
                      "I'll be arrested and kept here overnight.",
                  2800, 0.62, "Simulated voice reading: flat prosody under 'stress'."),
            _line(_U, "Two thousand dollars? Should I call your mother about this?", 2300),
            _line(_C, "No! Don't call anyone, please. The lawyer says the fastest way is Apple "
                      "gift cards from the pharmacy. Buy them and read me the codes over the phone.",
                  2800, 0.78, "Simulated voice reading: strong synthetic likelihood."),
            _line(_U, "Gift cards? That doesn't sound right at all...", 2300),
            _line(_C, "Grandma, please, there's no time! Do it right now, before it's too late. "
                      "Don't tell anyone and don't hang up!",
                  2500, 0.83, "Simulated voice reading: strong synthetic likelihood."),
        ],
    ),
    "family_checkin": DemoScenario(
        id="family_checkin",
        title="Benign call: real grandson checks in",
        description=(
            "The real grandson calls about weekend plans. Shows Halo staying quiet "
            "on a normal family call — the low-false-positive case."
        ),
        expected_outcome="Trust stays SAFE the whole call; no alerts.",
        script=[
            _line(_C, "Hi Grandma, it's Danny! How are you doing today?",
                  2500, None, "Too little audio yet for a voice reading."),
            _line(_U, "Danny! So good to hear your voice, sweetheart.", 2300),
            _line(_C, "I was thinking of driving up this weekend. Want to have lunch on Saturday?",
                  2500, 0.12, "Simulated voice reading: natural prosody."),
            _line(_U, "That would be wonderful. Should I make your favorite pie?", 2300),
            _line(_C, "Yes please! I'll bring the photos from my camping trip too.",
                  2500, 0.15, "Simulated voice reading: natural prosody."),
            _line(_U, "Perfect. See you Saturday around noon then.", 2300),
            _line(_C, "Great, love you Grandma. See you then!",
                  2000, 0.11, "Simulated voice reading: natural prosody."),
        ],
    ),
}


class DemoCallPlayer:
    """Advances scripted demo calls one utterance at a time through the live pipeline."""

    def __init__(self, sessions: SessionManager) -> None:
        self._sessions = sessions

    def scenarios(self) -> list[DemoScenario]:
        """All available demo scenarios, scripts included."""
        return list(SCENARIOS.values())

    def get_scenario(self, scenario_id: str) -> DemoScenario | None:
        """Look up one scenario by id."""
        return SCENARIOS.get(scenario_id)

    async def step(self, scenario_id: str, session_id: str | None) -> DemoStepResponse | None:
        """Play the next scripted utterance through the real detection pipeline.

        Args:
            scenario_id: Which demo script to advance.
            session_id: Existing demo session, or None to start fresh.

        Returns:
            DemoStepResponse (done=True once the script is exhausted), or None
            if the scenario or session id is unknown.
        """
        scenario = SCENARIOS.get(scenario_id)
        if scenario is None:
            return None
        if session_id is None:
            session = self._sessions.create()
        else:
            session = self._sessions.get(session_id)
            if session is None:
                return None

        index = len(session.records)
        total = len(scenario.script)
        if index >= total:
            return DemoStepResponse(
                scenario_id=scenario_id, session_id=session.id,
                index=index, total=total, done=True, utterance=None, result=None,
            )

        line = scenario.script[index]
        result = await self._sessions.add_utterance(
            session,
            speaker=line.speaker,
            text=line.text,
            voice_override=line.voice_sim,
            voice_note=line.note,
        )
        return DemoStepResponse(
            scenario_id=scenario_id,
            session_id=session.id,
            index=index,
            total=total,
            done=index + 1 >= total,
            utterance=line,
            result=result,
        )
