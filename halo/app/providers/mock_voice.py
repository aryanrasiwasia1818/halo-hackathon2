"""Heuristic synthetic-voice detector (mock mode) — pure numpy + stdlib wave.

Extracts lightweight signal features from a WAV chunk and maps them to a
0-1 "synthetic likelihood". This is honestly HEURISTIC-GRADE: production
systems use trained anti-spoofing models (e.g. AASIST, RawNet2). Features:

* spectral flatness — unnaturally smooth/tonal spectra raise suspicion
* pause regularity — TTS pauses are metronome-regular; humans are messy
* pitch-variance proxy — variance of zero-crossing rate; monotone audio is suspicious
* energy dynamics — flat loudness contours are suspicious

Missing/unparseable audio returns ``score=None`` so text-only mode keeps working.
"""
from __future__ import annotations

import io
import wave

import numpy as np

from ..models.schemas import VoiceAnalysis
from .base import SyntheticVoiceDetector

_EPS = 1e-10


def _read_wav(wav_bytes: bytes) -> tuple[np.ndarray, int]:
    """Decode PCM WAV bytes to a mono float array in [-1, 1] plus sample rate."""
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        sr = wf.getframerate()
        n_channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        raw = wf.readframes(wf.getnframes())
    if sampwidth == 1:
        data = (np.frombuffer(raw, dtype=np.uint8).astype(np.float64) - 128.0) / 128.0
    elif sampwidth == 2:
        data = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768.0
    elif sampwidth == 4:
        data = np.frombuffer(raw, dtype=np.int32).astype(np.float64) / 2147483648.0
    else:
        raise ValueError(f"Unsupported sample width: {sampwidth} bytes")
    if n_channels > 1:
        data = data[: (len(data) // n_channels) * n_channels]
        data = data.reshape(-1, n_channels).mean(axis=1)
    if data.size == 0:
        raise ValueError("WAV file contains no samples")
    return data, sr


def _frame(data: np.ndarray, frame_len: int, hop: int) -> np.ndarray:
    """Slice a 1-D signal into overlapping frames (n_frames x frame_len)."""
    if len(data) < frame_len:
        return data[np.newaxis, :]
    n = 1 + (len(data) - frame_len) // hop
    idx = np.arange(frame_len)[np.newaxis, :] + hop * np.arange(n)[:, np.newaxis]
    return data[idx]


def _extract_features(data: np.ndarray, sr: int) -> dict[str, float]:
    """Compute the heuristic feature set used for scoring."""
    frame_len = max(64, int(0.030 * sr))
    hop = max(32, frame_len // 2)
    frames = _frame(data, frame_len, hop)

    rms = np.sqrt(np.mean(frames ** 2, axis=1) + _EPS)
    energy_dynamics = float(np.std(rms) / (np.mean(rms) + _EPS))

    signs = np.sign(frames)
    signs[signs == 0] = 1
    zcr = np.mean(np.abs(np.diff(signs, axis=1)) > 0, axis=1)
    zcr_variance = float(np.var(zcr))

    # Spectral flatness on up to 200 evenly spaced frames (bounded compute).
    pick = frames[np.linspace(0, len(frames) - 1, min(200, len(frames))).astype(int)]
    mag = np.abs(np.fft.rfft(pick * np.hanning(pick.shape[1]), axis=1)) + _EPS
    flatness = float(np.mean(np.exp(np.mean(np.log(mag), axis=1)) / np.mean(mag, axis=1)))

    # Pause regularity: silence runs >= ~120 ms; low variance in pause length is robotic.
    silence = rms < max(0.10 * float(np.max(rms)), 1e-4)
    min_run = max(1, int(0.120 * sr / hop))
    runs: list[int] = []
    count = 0
    for s in silence:
        if s:
            count += 1
        else:
            if count >= min_run:
                runs.append(count)
            count = 0
    if count >= min_run:
        runs.append(count)
    if len(runs) >= 3:
        pause_regularity = float(1.0 - min(1.0, np.std(runs) / (np.mean(runs) + _EPS)))
    else:
        pause_regularity = 0.4  # too few pauses to judge — neutral prior

    return {
        "spectral_flatness": round(flatness, 4),
        "pause_regularity": round(pause_regularity, 4),
        "zcr_variance": round(zcr_variance, 6),
        "energy_dynamics": round(energy_dynamics, 4),
        "duration_sec": round(len(data) / sr, 2),
    }


def _score(f: dict[str, float]) -> float:
    """Map heuristic features to a 0-1 synthetic-likelihood score."""
    clamp = lambda x: max(0.0, min(1.0, x))  # noqa: E731
    s_pitch = clamp(1.0 - f["zcr_variance"] / 0.005)     # monotone pitch proxy
    s_energy = clamp(1.0 - f["energy_dynamics"] / 0.60)  # flat loudness contour
    s_pause = clamp(f["pause_regularity"])               # robotic pause spacing
    s_flat = clamp((0.25 - f["spectral_flatness"]) / 0.25)  # unnaturally smooth spectrum
    return clamp(0.30 * s_pitch + 0.25 * s_energy + 0.25 * s_pause + 0.20 * s_flat)


class MockHeuristicDetector(SyntheticVoiceDetector):
    """Dependency-light detector used when no external anti-spoofing API is configured."""

    mode = "mock"

    async def analyze(self, wav_bytes: bytes | None) -> VoiceAnalysis:
        """Analyze WAV bytes; return score=None (not an error) when audio is unusable."""
        if not wav_bytes:
            return VoiceAnalysis(
                score=None, grade="none",
                reason="No audio provided — running in text-only mode.",
                features={}, provider="mock-heuristic",
            )
        try:
            data, sr = _read_wav(wav_bytes)
        except Exception as exc:  # noqa: BLE001 — unparseable audio must not break a session
            return VoiceAnalysis(
                score=None, grade="none",
                reason=f"Could not parse WAV audio ({exc}) — continuing text-only.",
                features={}, provider="mock-heuristic",
            )
        features = _extract_features(data, sr)
        score = _score(features)
        return VoiceAnalysis(
            score=round(score, 3),
            grade="heuristic",
            reason=(
                "Heuristic-grade estimate from spectral flatness, pause regularity, "
                "pitch-variance proxy and energy dynamics. NOT a trained anti-spoofing "
                "model — treat as a weak signal, fused with transcript analysis."
            ),
            features=features,
            provider="mock-heuristic",
        )
