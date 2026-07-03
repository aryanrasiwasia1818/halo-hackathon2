# Halo 🛡️

**A guardian on every call that catches AI scams before they cost someone everything.**

Halo is a real-time AI-scam & deepfake **call bodyguard** — it scores every utterance of a
phone call for scam intent, fuses that with synthetic-voice evidence and escalation trends,
and collapses a live **trust score (100 → 0)** into SAFE / CAUTION / DANGER with plain-language
advice ("Hang up and call your bank's official number"). **Detection only** — Halo never
generates or clones voices.

---

## Quick Start

```bash
./install.sh && ./run.sh
```

Open **http://localhost:8002** — that's it. Halo works fully with **zero API keys** (mock mode).

## Manual setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # optional; defaults work
uvicorn app.main:app --host 0.0.0.0 --port 8002
```

### Windows notes

```bat
py -3 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --host 0.0.0.0 --port 8002
```

The bash scripts (`install.sh` / `run.sh`) need Git Bash or WSL; the manual commands above
work in plain CMD/PowerShell.

## Environment variables (`.env`)

| Variable | Default | Purpose |
|---|---|---|
| `OPENAI_API_KEY` | *(empty)* | If set, scam-intent classification uses an OpenAI chat model (**real mode**). Empty = offline weighted-rule classifier (**mock mode**). |
| `OPENAI_MODEL` | `gpt-4o-mini` | Chat model used in real mode. |
| `VOICE_DETECTOR_URL` | *(empty)* | If set, audio is sent to an external anti-spoofing API (**real mode**). Empty = built-in numpy heuristics (**mock mode**). |
| `PORT` | `8002` | HTTP port. |

## Mock vs real mode

* **Mock (default, zero keys):** scam intent comes from a deterministic weighted-rule engine
  (urgency phrases, gift-card/wire/crypto payment rails, impersonation, secrecy, OTP requests,
  threats, too-good offers); voice analysis uses pure-numpy heuristics on WAV files
  (spectral flatness, pause regularity, pitch-variance proxy, energy dynamics).
* **Real:** with `OPENAI_API_KEY`, each utterance is classified by an LLM returning strict
  JSON `{score, categories, reasons}` (rule hits are still attached for phrase highlighting);
  with `VOICE_DETECTOR_URL`, audio goes to an external anti-spoofing model API.
  **Both real providers fall back to mock automatically on any error** with `degraded: true`.
* The active mode is logged at startup and shown in the header badges + `GET /api/health`.

## 🎬 Judge demo script (90 seconds)

1. `./install.sh && ./run.sh` → open **http://localhost:8002**.
2. Click **▶ Run scam demo call**. A scripted "grandparent scam" transcript plays through the
   real pipeline (~2.5 s per line): a cloned-grandson voice claims to be in jail and demands
   bail money via gift cards.
3. Watch the **trust gauge collapse** — SAFE (85) → CAUTION at "don't tell Mom and Dad" →
   **DANGER** as bail + urgency stack up — while the **signal panel** fills with matched phrases
   ("gift cards", "read me the codes", "don't hang up") and the simulated voice reading climbs.
4. The **full-screen red alert** fires with an audible alarm and concrete advice.
5. Click **▶ Run safe demo call** — the real grandson calls about weekend plans. The gauge
   stays green the whole call: **no false positive**.
6. Bonus: paste your own transcript in the **Paste Transcript** tab, or upload a WAV in
   **Analyze Voice Note** to see the heuristic synthetic-voice breakdown.

> Note: demo calls are **text-only scripts**. The "voice" numbers in the demo are scripted,
> clearly-labeled *simulated* detector readings — Halo never creates deepfake audio.

## API surface

| Endpoint | What it does |
|---|---|
| `GET /api/health` | Status + active provider modes. |
| `POST /api/session` | Start a call-analysis session. |
| `POST /api/session/{id}/utterance` | Score one utterance `{speaker, text, audio_b64?}` → trust score, signals, alert. |
| `GET /api/session/{id}` | Session snapshot (trust history, alerts). |
| `POST /api/analyze/audio` | One-shot WAV upload → synthetic-voice estimate. |
| `GET /api/demo/scenarios` | The two scripted demo calls. |
| `POST /api/demo/{scenario_id}/step` | Advance a demo one utterance through the real pipeline. |

Interactive docs: **http://localhost:8002/docs**

## Project structure

```
halo/
├── install.sh / run.sh          # one-command setup & start
├── requirements.txt
├── .env.example
├── README.md / PROJECT_OVERVIEW.md
├── app/
│   ├── main.py                  # app factory, static mount, routers
│   ├── config.py                # Settings from env (.env supported)
│   ├── api/                     # thin routers (health, session, analyze, demo)
│   ├── services/
│   │   ├── fusion.py            # RiskFusionEngine: text+voice+escalation → trust score
│   │   ├── session_manager.py   # AnalysisSession + pipeline orchestration
│   │   └── demo_player.py       # scripted demo calls (scam + benign)
│   ├── providers/
│   │   ├── base.py              # ScamIntentClassifier / SyntheticVoiceDetector ABCs
│   │   ├── mock_classifier.py   # weighted rules (offline)
│   │   ├── real_classifier.py   # OpenAI LLM, strict JSON, mock fallback
│   │   ├── mock_voice.py        # numpy WAV heuristics
│   │   ├── external_voice.py    # external anti-spoofing API stub, mock fallback
│   │   └── factory.py           # real-if-key-else-mock selection (logged)
│   └── models/schemas.py        # pydantic v2 models
└── static/                      # dark guardian UI (no build step)
    ├── index.html
    ├── css/style.css
    └── js/app.js
```

## Troubleshooting

* **Port 8002 busy** — `PORT=8010 ./run.sh` (or edit `.env`).
* **`python3: command not found` (Windows)** — use `py -3` and the manual setup above.
* **No alarm sound** — browsers require a user gesture before audio; click a demo button
  first (the buttons initialize the audio context), and check the tab isn't muted.
* **WAV upload says "could not parse"** — only PCM WAV is supported (8/16/32-bit). Convert
  with `ffmpeg -i in.m4a -ar 16000 -ac 1 out.wav`. Text-only analysis still works without audio.
* **Real mode not activating** — restart the server after editing `.env`; check the startup
  log line and the header badges.
* **`ModuleNotFoundError`** — run via `./run.sh` (activates `.venv`), or re-run `./install.sh`.

## Ethics note

Halo is **detection-only**: it contains no voice-cloning or deepfake-generation code, and the
demo scam content is scripted text. Detection scores — especially the heuristic voice
analysis — are probabilistic and **can produce false positives and negatives**. Halo is a
seatbelt, not a verdict: it should prompt people to slow down and verify through official
channels, never to accuse a real caller automatically. Call audio is processed in-memory per
session and never persisted.
