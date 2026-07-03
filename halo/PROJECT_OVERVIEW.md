# Halo — Project Overview

*In the simplest possible terms.*

## What it does

Halo listens to a phone call (as text, and optionally audio) and answers one question,
over and over, in real time: **"How much should you trust this call right now?"**

It shows a big trust score that starts at 100. Every time the caller says something
scammy — "buy gift cards", "give me the OTP", "don't tell anyone", "do it right now" —
the score drops. If a voice sounds synthetic, it drops faster. When the score falls low
enough, Halo throws a full-screen red alarm and tells the person exactly what to do:
*"Hang up. Call your bank's official number."*

Halo only **detects**. It never creates or clones voices.

## How it works, end to end

Every utterance goes through the same four steps, whatever door it came in through:

1. **Scam-intent scoring (text).** The transcript line gets a 0–1 scam score.
   * *Mock mode (default, no keys):* a weighted rule engine matches known scam signals —
     urgency phrases, gift-card/wire/crypto payment demands, impersonation claims (IRS,
     bank security, "your grandson"), secrecy demands, OTP/credential requests, threats,
     too-good-to-be-true offers. Each hit reports the matched phrase + category + weight;
     the score is a calibrated sum.
   * *Real mode (OPENAI_API_KEY set):* an LLM classifies the line and returns strict JSON
     `{score, categories, reasons}`. If the API call fails for any reason, Halo silently
     falls back to the rule engine and marks the result `degraded: true`.
2. **Synthetic-voice scoring (audio, optional).** If an audio chunk is attached, it gets a
   0–1 "sounds synthetic" score.
   * *Mock mode:* pure-numpy heuristics on the WAV — spectral flatness, pause regularity,
     pitch-variance proxy (zero-crossing-rate variance), energy dynamics. Honestly labeled
     heuristic-grade.
   * *Real mode (VOICE_DETECTOR_URL set):* audio is POSTed to an external anti-spoofing
     model API; failures fall back to the heuristics.
   * *No audio / unreadable audio:* the voice score is simply `null` and everything else
     keeps working — **text-only mode is a first-class path, not an error.**
3. **Risk fusion (always local).** The `RiskFusionEngine` combines three signals:
   cumulative text risk across the whole session (so escalation over consecutive
   utterances raises risk), the strongest voice evidence heard so far, and an escalation
   trend (are the caller's recent lines getting worse?). The result is a trust score
   100 → 0 with a per-signal breakdown and human advice.
4. **Alert thresholds.** Trust ≥ 70 → **SAFE**. 40–69 → **CAUTION** (soft warning).
   Below 40 → **DANGER** (full-screen alarm + beep). An alert fires each time the level
   gets *worse*, so a call that decays SAFE → CAUTION → DANGER fires twice.

### The three ways in

* **Live-monitor path:** the UI (or any client) opens a session (`POST /api/session`) and
  streams utterances into it (`POST /api/session/{id}/utterance`), each with speaker,
  text, and optional base64 WAV. The gauge, signal panel and alerts update per utterance.
  The two demo buttons drive exactly this path with scripted transcripts (the "cloned
  grandson" voice readings in the demo are *simulated and labeled as such* — no deepfake
  audio exists anywhere in the project).
* **Paste-a-transcript path:** paste a suspicious call or voicemail transcript; Halo
  replays it line by line through the same pipeline and gives a final verdict. Useful
  after the fact ("Mom, forward me what they said").
* **Upload-voice-note path:** upload a WAV (`POST /api/analyze/audio`) and get a one-shot
  synthetic-voice estimate with the feature breakdown and an honest disclaimer.

### Fallback behavior, in one table

| Situation | What happens |
|---|---|
| No API keys at all | Everything runs in mock mode; the app is fully functional. |
| LLM call errors/times out | Rule engine answers instead, response marked `degraded`. |
| External voice API errors | Numpy heuristics answer instead, marked `degraded`. |
| No audio attached | Voice signal reported `null`; fusion re-weights to text + trend. |
| Corrupt/non-PCM WAV | Same as no audio, with a readable reason; the session continues. |

## Use cases & target users

* **Elderly protection (the headline case):** grandparent scams with cloned voices are
  exploding. Halo runs during the call and tells Grandma to hang up *before* she buys
  gift cards — and its benign-call demo shows it staying quiet on the real grandson.
* **Banks' fraud teams:** banks lose money reimbursing scam victims. Halo-style scoring
  can run on consented support lines or be offered to customers as an account-protection
  perk; the session API is drop-in for a fraud-ops dashboard.
* **Call centers:** agents are also scam targets (social-engineering the help desk).
  Halo can flag manipulation patterns aimed at agents in real time.
* **Everyday users:** a paste-the-transcript / upload-the-voicemail second opinion for
  "is this weird call legit?" moments.

## Tech stack — and why

| Choice | Why | Alternative we skipped — and why |
|---|---|---|
| **FastAPI + uvicorn** | Async, tiny, self-documenting (/docs), perfect for a demoable API in a weekend. | Flask/Django — less async-friendly, more ceremony for the same demo. |
| **Weighted rules + optional LLM** for scam intent | Deterministic, explainable (it shows the matched phrase!), works offline; LLM slots in when a key exists. | Fine-tuned classifier — needs data + training time a hackathon doesn't have. |
| **Numpy heuristics** for voice | Zero heavy deps, honest "weak signal" framing, runs anywhere. | Trained anti-spoofing models (AASIST, RawNet2) — genuinely better, but they drag in torch, GPUs and model weights; wrong trade-off for a hackathon. The provider ABC means they can be wired in later without touching the app. |
| **Local fusion engine** | The trust math must never depend on a third party — it always runs. | Letting the LLM decide the final score — opaque, slow, and dies offline. |
| **Plain HTML/JS/CSS** frontend | No build step: clone, run, demo. | React/Vite — nicer at scale, but adds a toolchain judges don't need. |
| **Web app (cloud-hostable)** | One URL to demo; works on any device. | On-device/phone integration — the real end-game for privacy and latency, but needs OS-level call access (Android telephony APIs, carrier partnerships). Browser extension — can't reach phone audio at all. |
| **In-memory sessions** | A call is minutes long; privacy-friendly (nothing persisted). | Redis/Postgres — operational weight with no demo payoff. |

## Workflow Diagram

```mermaid
flowchart TD
    subgraph Inputs
        A1[Live call demo\nscripted utterances] --> B
        A2[Pasted transcript\nline by line] --> B
        A3[WAV voice note upload] --> V2
    end

    B[POST /api/session/:id/utterance\nspeaker + text + optional audio] --> C{ScamIntentClassifier}
    C -->|OPENAI_API_KEY set| C1[RealLLMClassifier\nstrict JSON score/categories/reasons]
    C -->|no key / API error| C2[MockRuleClassifier\nweighted signal rules + matched phrases]
    C1 -.on error, degraded=true.-> C2

    B --> V{SyntheticVoiceDetector}
    V -->|VOICE_DETECTOR_URL set| V1[ExternalDetectorAPI\ntrained anti-spoofing model]
    V -->|no URL / error / no audio| V2[MockHeuristicDetector\nnumpy: flatness, pauses, ZCR, energy]
    V1 -.on error, degraded=true.-> V2

    C1 --> F
    C2 --> F
    V1 --> F
    V2 --> F
    F[RiskFusionEngine - always local\ncumulative text risk + sticky voice evidence\n+ escalation trend] --> G[Trust score 100 to 0]
    G -->|>= 70| S[SAFE - green halo]
    G -->|40 to 69| W[CAUTION - amber warning alert]
    G -->|< 40| D[DANGER - red full-screen alarm + beep\n+ advice: hang up, call official number]
    S & W & D --> U[Guardian UI: gauge, transcript bubbles,\nsignal panel, alert overlay]
```

### ASCII fallback

```
             +---------------------------+     +--------------------------+
  Inputs --->| Live demo (scripted call) |     | WAV voice-note upload    |
             | Pasted transcript lines   |     +------------+-------------+
             +-------------+-------------+                  |
                           v                                v
        POST /api/session/{id}/utterance          POST /api/analyze/audio
             {speaker, text, audio?}                        |
                           |                                |
        +------------------+-------------------+            |
        v                                      v            v
+---------------------+            +----------------------------+
| ScamIntentClassifier|            | SyntheticVoiceDetector     |
|  key set -> LLM     |            |  URL set -> external model |
|  else/error ->      |            |  else/error/no audio ->    |
|  weighted rules     |            |  numpy heuristics (or null)|
|  (degraded=true on  |            |  (degraded=true on         |
|   fallback)         |            |   fallback)                |
+----------+----------+            +-------------+--------------+
           |    text score + reasons             | voice score (or null)
           +------------------+------------------+
                              v
              +-------------------------------+
              | RiskFusionEngine (always local)|
              | cumulative text risk           |
              | + sticky voice evidence        |
              | + escalation trend             |
              +---------------+---------------+
                              v
                   Trust score 100 -> 0
              >=70 SAFE | 40-69 CAUTION | <40 DANGER
                              v
        Guardian UI: gauge + bubbles + signal panel
        DANGER -> full-screen red alarm + beep + advice
                 ("Hang up. Call the official number.")
```
