# COURTCUE

**Real-time terminoology cues for professional interpreters, on Even Realities G2.**

An interpreter in a hospital, courtroom or conference booth hears *"…the surgeons recommend a laparoscopic cholecystectomy"* and has a second to get it right. COURTCUE listens through the G2 microphone, recognises specialised terms against the session glossary, and puts one glanceable card on the lens: the term, its Arabic equivalent and a five-word definition. No transcript, no translation, no phone......

![Glossary cue on the G2 (Even Hub simulator)](docs/screens/03-glossary-cue-cholecystectomy.png)

| | |
|---|---|
| **Hackathon track** | 04 · AI Assistants & Work (Claude explains out-of-glossary terms, labelled unverified; glossaries import from Google Sheets) |
| **Who it's for** | Medical, legal and conference interpreters; first language pair English → Arabic (UAE), architecture language-pair agnostic |
| **Runs on** | Even Hub plugin (Vite + TypeScript, Even Hub SDK 0.0.16) + Python FastAPI backend |
| **Verified in** | Official Even Hub simulator 0.9.5 (no G2 hardware was available to us; see [Honesty](#what-is-real-and-what-is-simulated)) |
| **Demo video** | [Watch on YouTube](https://www.youtube.com/watch?v=g7RPTCIwc5E) (2:57) · [MP4 in repo](brag-output/brag.mp4); lens shots are real simulator frames, voices are synthetic (Kokoro TTS) |

---

## What the interpreter experiences

1. **Before the session (phone):** pick *Medical consultation · Abu Dhabi*, check the 22-term glossary (Arabic equivalents, lens definitions, pronunciations), confirm the disclosure, start.
2. **During the session (glasses only):** cards appear one at a time while people speak. Each card shows the term, the Arabic equivalent and a 5–8 word definition. Provenance is always on the card: `GLOSSARY`, `MY TERMS`, `NOT IN GLOSSARY · AI · UNVERIFIED` or `UNRECOGNISED TERM`. Most glossary hits appear **before the speaker has finished the sentence**.
3. **Acting without the phone:** temple touch, the R1 ring, the glasses' contextual menu, or a voice command such as *"Court Cue, save this term"*.
4. **After the session (phone):** counts (terms shown, glossary matches, unknown, saved, low confidence, repeats suppressed, active time). Unknown terms come with the engine's reason and a ≤12-word snippet. Fix the definition and equivalent, and one tap adds them to *My verified terms*, which the next session uses before any AI.

| | |
|---|---|
| ![Ready](docs/screens/01-ready.png) | ![Listening (real simulator mic)](docs/screens/02-listening-real-mic.png) |
| Explicit start; nothing listens before a tap | `● LISTENING` only when mic frames are really arriving |
| ![Unknown term saved](docs/screens/06-unknown-term-saved.png) | ![Sense chosen from context](docs/screens/07-context-sense-discharge.png) |
| Not in glossary: no invented definition, a stated reason, saved by voice | "Discharge" near *home/Thursday* means hospital discharge, not wound fluid |
| ![Claude explanation](docs/screens/11-ai-explanation.png) | ![AI define view](docs/screens/12-ai-define-view.png) |
| Out of glossary, explained live by Claude Sonnet 5.5, labelled `AI · UNVERIFIED` | Tap for the full explanation; Claude's own caution comes first |
| ![Translate view](docs/screens/05-translate-view.png) | ![Menu](docs/screens/09-menu.png) |
| Swipe in the detail view: define → translate → pronounce → other meaning | Double-tap menu (the root exit goes through the system dialog) |

### Read and write on G2

| Input | Live card | Detail view |
|---|---|---|
| **Tap** (temple or R1 ring) | Open details (long definition + source) | Back to live |
| **Swipe up / down** | Previous / newer card (history; returns to live after 15 s idle) | Cycle define → translate → pronounce → other meaning |
| **Long press** | Pause (microphone off) / resume | Pause / resume |
| **Double-tap** | Menu: Save · Explain with AI · Other meaning · Pause · End session · Exit COURTCUE | Menu |
| **Tap-then-hold** (OS contextual menu) | Save term · Explain term · Other meaning · Pause · Resume · End session | same |
| **Voice** | *"Court Cue, define / translate / pronounce last term"*, *"… save this term"*, *"… show previous term"*, *"… repeat definition"*, *"… other meaning"*, *"… pause assistance"* | |

Voice commands need the wake phrase, or must be one of the exact phrases ("save this term") spoken by the wearer (the G2 `speakerRole` says `self`). Interpreters talk constantly, so ordinary speech must never trigger an action; tests prove *"we need to save the patient"* does nothing. **Resume is touch-only by design**: pausing turns the microphone off, so there is nothing to hear a voice command with.

---

## How it works

```
 G2 mic (16 kHz PCM, 100 ms frames, speakerRole)
   │  Even Hub SDK audioEvent  →  WebView (phone)  →  WebSocket (1 role byte + PCM)
   ▼
 FastAPI backend ───────────────────────────────────────────────────────────────┐
   EnergySegmenter (adaptive noise floor, 0.6 s silence close, quiet-point cut) │
   ├─ interim pass: tiny.en on the last 4 s, ~1/s  → exact glossary hits only  │
   └─ final pass:   base.en + glossary hotwords     → everything below         │
          │                                                                     │
   TerminologyEngine (deterministic, no I/O, ~ms)                               │
     1 phrase match (term, aliases, expansion; longest wins)                    │
     2 spelled abbreviations ("H B A one C" → HbA1c; 2-letter needs capitals)   │
     3 sound-alike repair ("colosystectomy" → cholecystectomy, flagged "?")     │
     4 sense choice from context (same-sentence words ×5 vs older history)      │
     5 confidence = match × recogniser confidence × context                     │
     6 duplicate suppression (45 s per term)                                    │
     7 unknown-term spotting with a stated reason (-racetam, Latin, acronyms)   │
          │                                    │                                │
     glossary card  ─────────────────┐    unknown card "looking up…"            │
                                     │         │ async, only the one sentence   │
                                     │    Claude (structured JSON, known=false  │
                                     │    if unsure) → "AI · UNVERIFIED" card   │
   SQLite: term events, ≤12-word snippets for unknown/saved terms. No audio, no transcript.
   ▼                                                                            │
 Glasses: one card at a time, 2.5 s minimum dwell, "+N NEW" instead of stealing ┘
          focus, Arabic drawn into an image tile (the firmware font has no Arabic)
```

More detail: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · privacy: [docs/PRIVACY.md](docs/PRIVACY.md) · 3-minute demo script: [docs/DEMO.md](docs/DEMO.md)

### Why Arabic is an image

The G2 firmware font covers Latin, Cyrillic/Greek and CJK. We checked with Even Realities' own metrics library (`@evenrealities/pretext`): Arabic letters have zero advance width, so the firmware silently drops them. COURTCUE renders the target-language equivalent in the WebView (Noto Sans Arabic, bundled, so shaping and right-to-left layout are correct) and sends it as a 288×56 image tile. English stays in fast, flicker-free text containers. The same path covers Urdu and Hindi.

---

## What is real and what is simulated

| Capability | Status |
|---|---|
| G2 lens UI (text, list and image containers, menu, brightness) | **Real SDK calls**, verified in the official simulator. Not yet on hardware. |
| Glasses microphone | **Real**: `audioControl(true, Glasses)` → `audioEvent` PCM → backend. Verified in the simulator with the laptop microphone; the server confirmed frames arriving. |
| Temple, ring and menu input | **Real SDK events**, driven through the simulator automation API (tap, double-tap, swipe, long press, list select). The ring shares the same events (`eventSource` 2). |
| Speech recognition | **Real**: faster-whisper on the backend (base.en finals + tiny.en interim), glossary terms passed as hotwords. Optional Deepgram adapter written to its documented API but **not exercised** (no key). |
| Terminology engine | **Real** and deterministic; covered by the 81-test backend suite. |
| AI explanations | **Real, verified live**: Claude Sonnet 5.5 (`claude-sonnet-5-5`) with structured JSON output, refusal and timeout handling, and server-side fallbacks. Shown on the lens in the simulator. It needs `ANTHROPIC_API_KEY` in `backend/.env`; without one, unknown terms show `UNRECOGNISED TERM` and are saved, never guessed. |
| Demo: scripted speech | **Simulated speech**: script lines are injected as recognised text. The lens says `▶ DEMO · SCRIPTED SPEECH`. |
| Demo: recorded audio | **Real recognition** of a prepared recording (Windows speech synthesiser voice, generated by `make_demo_audio.ps1`). The lens says `▶ DEMO · RECORDED AUDIO`. |
| Typed test input | Text typed in the console; the lens says `TYPED INPUT · MIC OFF`. |

The listening indicator is computed, not decorative. `● LISTENING` appears only when the session is live, the socket is open, G2 frames arrived in the last 1.5 s, and the server has working recognition. Otherwise the lens says what is wrong: `○ MIC ON · NO AUDIO YET`, `△ NO SPEECH RECOGNITION`, `△ OFFLINE · RECONNECTING`, `■ PAUSED · MIC OFF`.

---

## Results (reproducible)

**Recorded-audio demos through real recognition** (synthetic voice, CPU only, this Windows laptop):

| Scenario | Glossary terms cued | Unknown terms flagged | Voice commands | Repeats suppressed |
|---|---|---|---|---|
| Medical (83 s) | 8 / 8 (cholecystectomy misheard as "colosystectomy", repaired and marked `?`) | levetiracetam (heard "levitiracetam", flagged via `-racetam`) | 2 / 2 | anticoagulant |
| Legal (52 s) | 10 / 10 | "prima facie" (Latin phrase) | 1 / 1 | defendant, affidavit |
| Conference (52 s) | 10 / 11 ("curtailment" heard as "Soaker Tailment"; shown as an unknown name, not a wrong definition) | "OPC" (acronym) | 1 / 1 | — |

**Timing (medical, real-time pacing):** 6 of 8 glossary cues reached the lens while the sentence was still being spoken (interim pass). The other two, and the unknown term, came from the final pass, 2.2–3.1 s after the sentence ended. 83 s of audio was processed in 83 s of real time, so the recogniser keeps pace.

```powershell
cd backend; .\.venv\Scripts\python scripts\stt_check.py data\demo_audio\medical.wav --domain medical --realtime
```

**Live Claude explanations** (Sonnet 5.5, effort low; one sentence of context each):

| Unknown term | Lens shows | Confidence | Latency |
|---|---|---|---|
| levetiracetam | Anticonvulsant drug for treating epileptic seizures · ليفيتيراسيتام | 0.97 | 2.9 s |
| prima facie | Sufficient evidence at first impression, unless rebutted · بحسب الظاهر | 0.95 | 3.4 s |
| OPC | Industrial data exchange standard family; OPC UA | 0.90 | 2.4 s |
| apixaban | Anticoagulant blood thinner drug · أبيكسابان | 0.97 | 2.6 s |
| zentraxolib (invented) | `UNRECOGNISED TERM`. Claude answered *not known*, so nothing was invented | 0.05 | 1.9 s |

The glasses show "Looking up…" at once and the card updates in place when the answer arrives, so the lens never waits on the network.

```powershell
cd backend; .\.venv\Scripts\python scripts\ai_check.py
```

**Automated tests:** 81 backend tests. The engine has one test per brief scenario: known, unknown, repeated, ambiguous meanings, abbreviations, misrecognition, low confidence, Arabic-source. The rest cover voice-command safety, the Claude adapter's failure modes, the full session flow over the WebSocket, pause dropping audio, reconnect state, unexpected disconnects, deletion, CSV import, interim cues and a schema check that no audio or transcript can be stored.

**Simulator check:** `glasses/scripts/sim-check.mjs` records every distinct lens frame through the simulator automation API and fails on missing glyphs or uncaught errors. Last runs: 0 problems.

---

## Setup

**Prerequisites:** Python 3.11+, Node.js 22+, Windows/macOS/Linux. For the glasses: the Even Realities app (2.2.10+) with developer mode, or the Even Hub simulator.

### 1 · Backend

```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt -r requirements-stt.txt
copy .env.example .env   # optional: ANTHROPIC_API_KEY, DEEPGRAM_API_KEY, model choices
.\.venv\Scripts\python -m uvicorn courtcue.main:app --app-dir . --host 0.0.0.0 --port 8787
```

The first start downloads the Whisper models (~75 MB tiny.en + ~140 MB base.en) into `backend/models/`. `GET http://localhost:8787/api/health` shows which speech and AI providers are actually available.

### 2 · Glasses app

```powershell
cd glasses
npm install
npm run dev          # http://127.0.0.1:5191 (the backend is found at <same host>:8787)
```

**Simulator:**

```powershell
npx evenhub-simulator "http://127.0.0.1:5191/?sample=medical&demo=script" --automation-port 9898
```

`?sample=medical|legal|conference` creates a fresh session. `&demo=script|audio|typed` starts a demo mode. A URL can never start the microphone; that always needs a tap.

**Real G2 (developer mode):** run the backend and the dev server on the same LAN, then:

```powershell
npx evenhub qr --url http://<your-lan-ip>:5191
```

**Package (.ehpk):**

```powershell
$env:COURTCUE_API="https://your-backend.example"; npm run pack
```

`scripts/manifest.mjs` writes the network whitelist (HTTP + WS origins) for that backend into `build/app.json`. Never put API keys in the app: they live in `backend/.env`.

### 3 · Demo audio (optional, Windows)

```powershell
powershell -ExecutionPolicy Bypass -File backend\scripts\make_demo_audio.ps1
```

This writes `backend/data/demo_audio/{medical,legal,conference}.wav` (16 kHz mono, the G2 microphone format) for the recorded-audio demo.

### Tests

```powershell
cd backend; .\.venv\Scripts\python -m pytest -q
cd glasses; npx tsc --noEmit
node glasses/scripts/sim-check.mjs --seconds 60 --out sim-frames --input "click@15,down@18,double_click@25"
```

---

## Privacy

- **Explicit start, visible state, real pause.** Nothing listens until you tap Start. The lens always shows the listening state. Pause calls `audioControl(false)` on the glasses *and* the server drops any frame that still arrives.
- **No audio stored, no transcript stored.** Audio exists only in memory while a phrase is recognised. The database has no transcript table.
- **Only terminology events are kept**, plus a ≤12-word snippet for unknown or saved terms (`COURTCUE_KEEP_SNIPPETS=false` turns that off).
- **What leaves your server:** with AI on, only the unknown term and the one sentence it was heard in go to Anthropic. With Deepgram configured, live audio goes to Deepgram. The default local recogniser sends nothing anywhere.
- **Deletion:** delete one session from its review screen, or all sessions from Settings.
- **Not advice, not authoritative:** COURTCUE is terminology support. Sample Arabic renderings are working equivalents labelled *unverified*, not official or legal translations. AI output is always labelled *AI · unverified*.
- **Encryption:** only as good as your deployment. Serve the backend over HTTPS/WSS; a LAN demo is not encrypted, and the app says so.

Details: [docs/PRIVACY.md](docs/PRIVACY.md).

---

## Who would pay, and why it can be trusted

- **Users:** professional interpreters in hospitals, courts, arbitration centres and conferences. In the UAE that work runs daily in Arabic and English, alongside Urdu, Hindi and others.
- **Buyers:** interpreting agencies and the hospitals, courts and event organisers that employ interpreters. They care about accuracy, and a shared glossary per client or event is already how agencies prepare.
- **Model:** a per-interpreter subscription for the glasses app. Institutional licences add shared, verified glossaries per department or client, and a self-hosted backend so recognition stays inside their network. The backend already runs on the customer's own machine by default.
- **Why it can be trusted:**
  - The deterministic glossary comes first, and every card says where it came from.
  - AI output is labelled unverified, and Claude is asked to say "not known" rather than guess.
  - No audio or transcript is stored.
  - Every term the interpreter verifies after a session grows their own glossary.
- **What we'd validate next:** a pilot with practising medical and court interpreters, measuring missed-term rates with and without the lens, and how often they glance at it.

---

## What broke, and how we fixed it

| Symptom | Cause | Fix |
|---|---|---|
| Cards for terms nobody said (`…control. HbA1c,`) | Glossary hotwords make Whisper "hear" terms in trailing silence | Drop words that start after the last voiced moment, plus dangling low-probability words |
| `cholecystectomy` → `colosystectomy` missed | Edit distance too large | Sound-alike key (ch→k, c→s/k, vowels collapsed); repairs are always marked `?` |
| Cues 3–7 s late in real time | Final and interim passes shared one CPU worker | Interim passes on tiny.en in their own thread, last 4 s only; finals never wait |
| Thin bars beside the status line in the simulator | 32 px container minus 2×4 px padding < the 27 px firmware line, so the firmware drew a scrollbar | Inner height ≥ lines × 27 px everywhere |
| `● LISTENING` never lit although audio flowed | The server only reported listening on status changes | Glasses derive it from frames actually sent; the server pushes listening changes to observers |
| "HbA1c" shown as "HBA1C" | Blanket uppercase | Keep the case of mixed-case and alphanumeric abbreviations |
| Commands failed: "Define Last Term and" | Recogniser tacks fillers onto short utterances | Strip trailing fillers before matching command grammar |

---

## Known limitations

- **No G2 hardware tested.** Everything was verified in the official simulator, which Even Realities describes as a supplement to hardware testing. Bluetooth image timing on real glasses (others report 150–500 ms per tile) is untested.
- **CPU recognition speed** depends on the backend machine. On slow machines set `COURTCUE_WHISPER_INTERIM_MODEL=none`, or use a GPU (`COURTCUE_WHISPER_DEVICE=cuda`), or Deepgram.
- **Speech recognition errors are real.** The engine repairs sound-alikes and never shows a confident wrong definition, but a term the recogniser mangles beyond recognition is missed or shown as unknown.
- **Background/locked phone:** the plugin follows the SDK lifecycle guidance (re-arms the mic on foreground, restores the session from storage, reconnects the socket), but the 5-minute lock test needs a beta build on a real phone.
- **Arabic-source sessions** work in the engine (tested), but the bundled demo scripts and recordings are English-source.
- **Speaker roles** (`self` / `other`) come from the Even app's audio algorithm. The simulator reports `unknown`, so we haven't been able to observe them.

---

## Repository layout

```
backend/   FastAPI app, terminology engine, STT + AI providers, sample glossaries, tests, scripts
glasses/   Even Hub plugin: lens renderer, input, mic, live socket, phone/desktop companion
docs/      architecture, privacy, demo script, submission text, simulator screenshots
brag-output/  the demo film as code (HyperFrames): plan, voiceover, timing tools, 12 scenes, render
```

## Built during the hackathon

All code in this repository was written during Heads Up (23–29 Nov 2026); nothing existed before. Third-party pieces are libraries only:
- Backend: FastAPI, SQLAlchemy, faster-whisper (with the OpenAI Whisper models), Anthropic Python SDK, websockets, numpy.
- Glasses: Even Hub SDK, `@evenrealities/pretext`, Vite, Noto Sans Arabic via `@fontsource` (SIL OFL).
- Demo film: HyperFrames (HTML rendered to video), Kokoro text-to-speech on device, faster-whisper for word timing, sound effects from the HyperFrames bundled library. No music.

We also read other teams' public hackathon repositories for platform lessons (no code copied). They include serialising bridge calls with timeouts (Warden), resolving CLICK_EVENT=0 inside each envelope (pulsehud), dropping tap-then-hold menu gestures (Onhand), queueing audio while the socket connects (Onhand), container ID ordering (Warden), and failing simulator runs on missing glyphs (pulsehud).
