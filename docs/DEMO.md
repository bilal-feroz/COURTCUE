# 3-minute demo

Repeatable and works without live speech: the scripted mode injects the same lines every time, and the recorded-audio mode runs the same recording through real recognition.

## Setup (before recording)

```powershell
# terminal 1: backend
cd backend; .\.venv\Scripts\python -m uvicorn courtcue.main:app --app-dir . --host 0.0.0.0 --port 8787
# terminal 2: glasses app
cd glasses; npm run dev
```

Have the simulator ready but don't start it yet. Use `demo=audio` to show real recognition (needs `make_demo_audio.ps1` to have been run once), or `demo=script` for a fully deterministic run:

```powershell
npx evenhub-simulator "http://127.0.0.1:5191/?sample=medical&demo=audio" --automation-port 9898
```

To record the lens frames for editing:

```powershell
node glasses/scripts/sim-check.mjs --seconds 85 --out demo-frames
```

## Script

| Time | Show | Say |
|---|---|---|
| 0:00–0:20 | Title card, then the phone companion with the medical sample | "Medical interpreters hear terms like *cholecystectomy* mid-sentence and can't look away to search. Missing one word can change the meaning of a consultation." |
| 0:20–0:40 | Session card: Medical · EN → AR · 22-term glossary; the disclosure checkbox; Start | "Before the session the interpreter loads a glossary: Arabic equivalents, five-word definitions, pronunciations. Nothing listens until they start." |
| 0:40–1:20 | Lens: ECG / myocardial infarction, anticoagulant, HbA1c, laparoscopic cholecystectomy | "One card at a time, the Arabic drawn on the lens. The G2 font has no Arabic, so we render it. Cards often arrive before the doctor finishes the sentence. The repeated *anticoagulant* stays quiet." |
| 1:20–1:50 | Lens: `LEVETIRACETAM ?`, "Looking up…" for about 3 s, then the Claude card: *Anticonvulsant drug for treating epileptic seizures* · ليفيتيراسيتام · `NOT IN GLOSSARY · AI · UNVERIFIED` | "Not in the glossary. Claude explains it in a few words, clearly labelled *AI, unverified*. If Claude isn't sure, the card says *Unrecognised term* instead. COURTCUE never invents a definition." |
| 1:50–2:15 | Voice: *"Court Cue, define last term"*: the full explanation, with Claude's own caution first. Then *"Court Cue, save this term"*: ★ and "SAVED FOR REVIEW". Then a long-press: `■ PAUSED · MIC OFF` | "Hands-free: a wake phrase, a temple tap or the ring. Pause really turns the microphone off." |
| 2:15–2:40 | Phone review: counts; levetiracetam with its snippet; type the verified definition and Arabic; *Add to my glossary* | "After the session, unknown terms become verified glossary entries, and the next session recognises them as *MY TERMS*." |
| 2:40–3:00 | Lens close-up | "COURTCUE does not replace interpreters or translate conversations for them. It gives them terminology support at the exact moment they need it, without forcing them to look away." |

## Checklist before recording

- [ ] `backend/.env` has `ANTHROPIC_API_KEY` and `COURTCUE_CLAUDE_MODEL=claude-sonnet-5-5`, and `http://127.0.0.1:8787/api/health` shows `"ai": {"available": true}`.
- [ ] Old test sessions removed: *Privacy & settings → Delete all session data* (glossaries stay).
- [ ] The simulator URL uses `127.0.0.1:5191`, COURTCUE's dedicated dev port.
- [ ] Windows notifications muted; the simulator window sized so the lens is large.

## Variants

- Legal: `?sample=legal&demo=audio` shows injunction, affidavit, the contract sense of *consideration*, "prima facie" flagged as Latin, and the repeated defendant and affidavit suppressed.
- Conference: `?sample=conference&demo=audio` shows digital twin, SCADA, the energy sense of *plant*, and "OPC" flagged as an acronym.
- No microphone or recognition at all: `demo=script` gives the same visuals with injected text, and the lens says `DEMO · SCRIPTED SPEECH`.
- Live microphone in the simulator: `?sample=medical`, then tap the glasses (or POST `{"action":"click"}` to the automation API) and speak into the laptop microphone.
