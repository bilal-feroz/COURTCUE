# Brag Plan: COURTCUE

## What is this app?
Real-time terminology cues for professional interpreters on Even Realities G2: the glasses listen, the backend spots specialised terms, and one glanceable card (term, Arabic equivalent, five-word definition) appears on the lens.

## The angle
A short film about one second. An interpreter in an Abu Dhabi consultation hears "cholecystectomy" and has about a second to get it right. Act I makes that second feel heavy (the old way: look down at a phone, lose the next sentence). Act II replays the same moment with COURTCUE: the answer is already in the line of sight. Act III is proof and a quiet, confident close. It's a hackathon demo, so it must also carry the facts judges score: real lens frames from the official simulator, read and write in one gesture, honesty about AI and privacy.

## Hook (first 2-3 seconds)
Black frame, a single ECG trace drawing across, then "ABU DHABI · 09:14" in quiet type. The doctor's sentence assembles word by word, and the word *cholecystectomy* glows amber and refuses to resolve.

## Key moments (the middle)
- The real lens: the 576×288 simulator frame for CHOLECYSTECTOMY scaled up crisp, with callout lines pointing to Term / Arabic equivalent / definition / provenance.
- Montage of real cards (myocardial infarction, HbA1c with its expansion, anticoagulant then "repeat stays quiet", discharge: hospital vs wound, picked from context words).
- levetiracetam: "Looking up…" → Claude Sonnet 5.5 card labelled AI · UNVERIFIED; an invented word comes back UNRECOGNISED. "It never invents a definition."
- Read and write: tap / swipe / ring / voice ("Court Cue, save this term" → ★ SAVED FOR REVIEW) / long press → ■ PAUSED · MIC OFF.

## Outro / punchline
Proof card (28/29 terms through real speech recognition · 81 tests · official Even Hub simulator), then the closing line and the COURTCUE mark.

## User flow worth showing
Choose a sample session on the phone → tap the glasses to start listening → cards arrive while the doctor speaks → save an unknown term by voice → review after the session turns it into a verified glossary entry.

## Tone
- Preset: cinematic
- Creative direction: quiet medical-thriller title sequence that turns into a precise product film; no music, the voice and the silence carry it.
- Interpretation: long dark frames, big condensed caps for chapter lines, slow arrivals that land dead still, green G2 light as the only saturated colour once the product appears (amber only for the problem). Restraint over spectacle.

## Format: landscape — 1920x1080
## Duration: ~175 s (user asked for a 3-minute hackathon demo; the 15–25 s brag default is overridden by that request and the hackathon's 3-minute limit)

## Visual identity (from the project)
- Background: #07090A (near-black; the lens is black where nothing is lit)
- Accent: #3CFA44 (G2 OS green, `--green` in glasses/src/phone/styles.css)
- Problem accent: #F2C14E (`--amber` in the same file)
- Text: #E8EBE7 (`--text`), muted #9AA198 (`--muted`)
- Display font: Oswald (bundled, condensed caps for cinematic chapter lines)
- Body font: Inter (bundled) for labels and subtitles; IBM Plex Mono for technical tags; Noto Sans Arabic (from the project's bundled font) for Arabic
- Strongest visual element: the real G2 lens frames captured from the Even Hub simulator (green on black, Arabic tile right-aligned)

## Share copy (draft)
COURTCUE. The right term, its Arabic equivalent and five words that explain it, on Even Realities G2, before the doctor finishes the sentence.

## Audio direction
- Role: voice-led, intentional silence for music (user asked for no background music)
- Music: none (user request)
- Music treatment: none
- Music cue guidance: unavailable by design (no music); the voiceover is the clock
- Audio-reactive treatment: none
- SFX posture: sparse; low high-frequency risk only; each sound has a visible cause (card landing on the lens, logo mark, tap, pause)
- Audio-coupled moments: lens card landing (soft drop), COURTCUE title mark (deep bell, once), simulated tap/ring (soft click), ★ saved (light pop), pause (soft switch)
- Restraint rule: nothing harsh or bright; voice EQ'd warm (gentle de-ess, soft top end), normalised; SFX 3–6 dB under the voice

## Voiceover script
Voice: Kokoro af_heart (warm), slightly slowed. One clip per scene; scene lengths follow the voice.

1. Cold open — "Abu Dhabi. A hospital consultation. A doctor speaks, a patient listens… and in between, an interpreter carries every single word. Then a word arrives that they've never heard. Cholecystectomy. And they have about a second to get it right."
2. The old way — "Look down at a phone, and the next sentence is already gone. In a clinic, or a courtroom, one missed word can change what someone agrees to."
3. Title — "So we built Court Cue. Terminology cues for interpreters, on Even Realities G2."
4. The glasses — "The glasses listen through their own microphones, only after the interpreter taps start. Court Cue finds the specialist terms, and places one quiet card in their line of sight."
5. First cue — "The term. Its Arabic equivalent, drawn right on the lens. And five words that explain it. Often there before the doctor has even finished the sentence."
6. Flow — "One card at a time. Abbreviations, expanded. Repeats stay quiet. And when a word has two meanings, like discharge, Court Cue reads the sentence around it, and picks the right one."
7. Unknown — "When a term isn't in the glossary, Claude explains it in a few words, clearly marked unverified. And if even Claude isn't sure, the card simply says so. Court Cue never invents a definition."
8. Control — "Everything happens on the glasses. Tap for details. Swipe for history. Use the ring, or just say: Court Cue, save this term. A long press pauses, and the microphone really turns off."
9. Trust — "No audio is stored. No transcript is stored. The listening light only shines when sound is really arriving, and every card shows where it came from."
10. Review — "After the session, unknown terms become verified glossary entries. Next time, they're simply known."
11. Proof and close — "Twenty-eight of twenty-nine terms caught, through real speech recognition. Eighty-one automated tests. Verified in the official Even Hub simulator. Court Cue doesn't replace interpreters. It gives them the right word, at the exact moment they need it… without ever looking away."

## Storyboard

### Scene 1 — Cold open — ~22s
Black. ECG trace draws across. "ABU DHABI · 09:14" small caps. Three silhouettes (doctor · interpreter · patient) as minimal line figures; speech words flow from the doctor toward the interpreter. The doctor's sentence assembles word by word: "…the surgeons recommend a laparoscopic CHOLECYSTECTOMY". The last word glows amber, letters jitter, a 1.0 s countdown ring closes.
Sequential/interaction: yes — sentence words arrive one by one with the voice; countdown ring.
Audio intent: near silence under the voice; one low soft thud when the word stalls.
Transition mood: dramatic (dip to black) → Scene 2

### Scene 2 — The old way — ~13s
A phone slides up into frame: a glossary search typing "chole…", results loading. Behind it, the doctor's next sentences scroll past and blur out, struck through: "pause the anticoagulant before the operation" / "discharge on Thursday". Counter "2 sentences missed". Amber only.
Sequential/interaction: yes — typing in the search field; missed lines blur away one by one.
Audio intent: tension through silence; soft key ticks on typing.
Transition mood: hard (the phone drops away) → Scene 3

### Scene 3 — Title — ~8s
"WHAT IF THE ANSWER WAS ALREADY IN YOUR LINE OF SIGHT?" (two lines, Oswald, words light up), then COURTCUE slams in green, subline "Terminology cues for interpreters · Even Realities G2".
Audio intent: one deep bell on the mark.
Transition mood: green light floods → Scene 4

### Scene 4 — The glasses — ~14s
Stylised G2 glasses (drawn, not branded) on black; lens glows green. Callouts with lines pop out: "4-mic array · listens only after you tap start", "576 × 288 monochrome green display", "Temple touch · R1 ring". Camera pushes into the right lens.
Sequential/interaction: yes — three callouts arrive one by one as the voice names them.
Audio intent: soft drop per callout (first and last only).
Transition mood: push through the lens → Scene 5

### Scene 5 — First cue (real lens) — ~16s
The real simulator frame CHOLECYSTECTOMY fills the lens, scaled 2.4× crisp. Callout lines point to: TERM, ARABIC EQUIVALENT (drawn as an image: the G2 font has no Arabic), 5-WORD DEFINITION, PROVENANCE · GLOSSARY. A small chip: "before the sentence ends".
Sequential/interaction: yes — callouts one by one on the voice.
Audio intent: soft drop when the card lands.
Transition mood: blur swap on one stage → Scene 6

### Scene 6 — Flow montage — ~17s
Real frames in sequence inside the same lens: MYOCARDIAL INFARCTION → HbA1c (callout "abbreviation expanded") → ANTICOAGULANT (a second mention: "repeat stays quiet" stamp, card does not change) → DISCHARGE: sentence words "home · Thursday" glow and point to "hospital discharge"; alt sentence "from the wound" points to "fluid discharge".
Sequential/interaction: yes — card swaps; context words highlight.
Transition mood: blur swap → Scene 7

### Scene 7 — Unknown + Claude — ~19s
Sentence "…prescribed levetiracetam…"; lens shows LEVETIRACETAM ? "Looking up…" then the real Claude card (Arabic ليفيتيراسيتام, "Anticonvulsant drug for treating epileptic seizures", NOT IN GLOSSARY · AI · UNVERIFIED). Chip: "Claude Sonnet 5.5 · one sentence of context". Then "zentraxolib" → UNRECOGNISED TERM. Big line: "IT NEVER INVENTS A DEFINITION."
Transition mood: hard cut → Scene 8

### Scene 8 — Read and write — ~19s
Gesture row: TAP · SWIPE · RING · VOICE · HOLD, each lighting up as named; lens reacts (detail view, history ◀ 4/6, voice bubble "Court Cue, save this term" → ★ SAVED FOR REVIEW frame, long press → ■ PAUSED · MIC OFF frame).
Sequential/interaction: yes — simulated gestures with real resulting frames.
Audio intent: soft click on tap, light pop on saved, soft switch on pause.
Transition mood: dip → Scene 9

### Scene 9 — Trust — ~13s
Typographic stack: NO AUDIO STORED. / NO TRANSCRIPT STORED. / ● LISTENING ONLY WHEN SOUND IS ARRIVING. / EVERY CARD SAYS WHERE IT CAME FROM. Real listening frame small at the side.
Transition mood: slide → Scene 10

### Scene 10 — Review — ~11s
Phone companion review screen (real UI recreated from the app): counts, levetiracetam with snippet and "AI suggests…", Add to my glossary → next session card label "MY TERMS".
Transition mood: crossfade → Scene 11

### Scene 11 — Proof and close — ~24s
Three numbers land: 28/29 · 81 · Even Hub simulator; track chip "Track 04 · AI Assistants & Work". Then the closing line in two sentences, then COURTCUE mark with github.com/bilal-feroz/COURTCUE.
Audio intent: silence, one bell on the mark.

**Music mood for this video:** none (user request)
**Audio summary:** a calm, warm narrator over near-silence, with a handful of soft, motivated sounds where cards land and gestures happen.

Grounding note: every product claim above is in the README/docs (28/29, 81 tests, Sonnet 5.5, never invents, no audio/transcript stored, pause turns the mic off, explicit start). Patient and doctor are fictional; no names appear.

## v2 cut (after review: "make it flow")

Feedback: the first cut had a weak hook, 3–6 s of silence at every scene change, and nothing pulling the viewer forward.

- **Hook (0:00–0:07), cold open.** A flat heartbeat line, then the doctor's own voice: "…the surgeons recommend a laparoscopic *cholecystectomy*". The word slams in from the right, smeared. A one-second counter ticks to zero, the word is gone, and a green lens card flashes for a few frames. The narrator says "Remember this sentence. It's coming back." That leaves an open question the viewer carries into the film.
- **The one moment (0:58).** The glasses shot pushes into the lens, the card rewinds away, and the same doctor line plays again. This time the card snaps on right after "cholecystectomy" while the doctor is still talking. A real stat from the README shows: 6 of 8 cues landed mid-sentence. Problem and solution use the same sentence.
- **Inside that second (1:16).** The cue lens shrinks into its place at the end of a pipeline. A packet travels mic → speech recognition → terminology engine → lens, with a dashed branch to Claude for unknown terms only. Every node says what is really there.
- **Perfect loop.** The last frame is the first frame: the COURTCUE mark folds into the same flat line and gives one heartbeat.
- **Eye path.** One focal point per beat. Whips move left (forward), callouts point at the lens edge, and match cuts keep the eye on the lens: glasses → lens → anatomy → pipeline.
- **Smear frames.** `data-motion-blur="on"` on the root smears every fast move at render time. Whip seams smear the outgoing scene left and the next one in from the right. The hook's word slam and the pipeline packet stretch along their path.
- **Anticipation.** The frame leans back before the slam, the lens edge charges before the card snaps, and swells and risers lead into each reveal.
- **Never silent.** Cuts follow the voice (L-cuts), so gaps between lines dropped from 3–6 s to under 1 s. A synthesised bed runs underneath: hospital room tone with a distant monitor, then clean air from the title on. Whooshes, ticks, heartbeats, snaps and soft impacts sit on visible actions. Still no music.
- Length 2:57 (177.0 s), under the 3-minute limit.
