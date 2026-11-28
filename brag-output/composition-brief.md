# Hyperframes Composition Brief: COURTCUE

## Objective
A cinematic, narrated hackathon demo film for COURTCUE (Heads Up hackathon, 3-minute limit).

## Output
- Composition directory: `brag-output/composition/`
- Rendered video: `brag-output/brag.mp4`
- Format: landscape — 1920x1080, 30 fps
- Duration: 166.5 s (scene slots in `vo/timeline.json`; the user asked for a ~3-minute demo, overriding the 15–25 s brag default)

## Source Material
- Project root: repo root (`README.md`, `docs/*.md`, `glasses/src/lens/model.ts`, `glasses/src/phone/styles.css`, `backend/courtcue/live/cards.py`)
- Product name: COURTCUE
- Tagline: "Terminology cues for interpreters" · "Real-time terminology cues for professional interpreters, on Even Realities G2."
- Key visual: 20 real 576×288 lens frames captured from the official Even Hub simulator (`assets/lens/*.png`), shown crisp (nearest-neighbour) inside a lens stage with callout lines.
- Copy that must appear verbatim (from the product): GLOSSARY · UNVERIFIED, NOT IN GLOSSARY · AI · UNVERIFIED, UNRECOGNISED TERM, MY TERMS, ★ SAVED FOR REVIEW, ■ PAUSED · MIC OFF, ● LISTENING, "Court Cue, save this term", 28 of 29, 81 tests, Even Hub simulator, Claude Sonnet 5.5.

## Creative Direction
- Tone preset: cinematic
- Creative direction: quiet medical-thriller title sequence that turns into a precise product film; voice-led, no music.
- Interpretation: dark frames, condensed caps for chapter lines, arrivals that land and hold still, green G2 light as the only saturated colour after the reveal, amber only for the problem.
- Angle: one second of an interpreter's day, before and after COURTCUE (see brag-plan.md).
- Hook: ECG trace + "ABU DHABI · 09:14" + the doctor's sentence stalling on CHOLECYSTECTOMY.
- Outro: closing line, then the COURTCUE mark and repo link.
- Avoid: generic SaaS language, filler visuals, waveform/visualiser bars, breathing/pulsing titles, invented claims.

## Visual Identity
- Background #07090A; panels #121513; hairlines #2A2F2B
- Text #E8EBE7; muted #9AA198
- Accent (G2 green) #3CFA44; problem accent (amber) #F2C14E
- Display: Oswald 500/700 (bundled); body: Inter 400/700 (bundled); tech labels: IBM Plex Mono (bundled); Arabic: Noto Sans Arabic Bold (`assets/fonts/`)

## Storyboard
Scene contract and voiceover in `brag-plan.md`; exact slots and word anchors in `vo/timeline.json`.
1. open 22 s · 2. oldway 12.5 s · 3. title 10.5 s · 4. glasses 14.5 s · 5. cue 13 s · 6. flow 15 s · 7. unknown 15.5 s · 8. control 15.5 s · 9. trust 12.5 s · 10. review 9.5 s · 11. proof 12 s · 12. close 14 s

## Audio
- Role: voice-led, intentional silence (no music, by request)
- Voice: Kokoro af_heart at 0.93×, EQ'd warm (de-ess, −2.5 dB above 7 kHz, +1.5 dB at 180 Hz), −17 LUFS per clip; one `<audio>` per scene clip
- SFX: soft, low-HF picks only, each with a visible cause: card landing (impactSoft_medium), callout/saved accents (bong_001), tap/ring (click2/click_003), pause (switch_007), title and close mark (impactBell_heavy_000/003), three soft key ticks for the phone search. 3–6 dB under the voice.
- Captions: word-timed groups from transcribing the generated narration, text from the written script; one captions host.

## Hyperframes Instructions
Use the hyperframes contract (scene files in `compositions/`, `<template>`, `#root`, fromTo, registered timelines), `hyperframes check` as the gate, local render. Keep content above y≈900 so subtitles own the bottom band.
