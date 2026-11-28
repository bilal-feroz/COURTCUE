# Architecture

## Components

| Piece | Where it runs | Responsibility |
|---|---|---|
| `glasses/` Even Hub plugin | WebView inside the Even Realities app on the phone; the G2 is its display and input | Lens pages, gesture handling, glasses microphone, live socket, phone companion UI |
| `backend/` FastAPI | A machine you control (laptop on the LAN for a demo, a server in production) | Speech recognition, terminology engine, AI fallback, persistence, review API |
| SQLite (default) | backend/data/courtcue.db | Glossaries, sessions, term events. Any SQLAlchemy URL works (`COURTCUE_DATABASE_URL`), e.g. PostgreSQL |

The plugin talks to the backend only through `fetch` and one WebSocket per session. Both origins must be in the `app.json` network whitelist; `glasses/scripts/manifest.mjs` writes them at pack time. The backend sends CORS headers. API keys exist only on the backend.

## Live protocol (`/ws/live/{session_id}`)

**Client → server**
- Binary frame: `[role byte][PCM s16le 16 kHz mono]`, role 0 unknown, 1 self (wearer), 2 other, taken from the SDK's `AudioEvent.speakerRole`.
- JSON:
  - `start {mode: live_mic|demo_script|demo_audio|typed}`
  - `pause`, `resume`, `end`
  - `command {intent, cue_id, via}`
  - `mic_state {on, source}`
  - `typed {text, role}`
  - `ping`

**Server → client**
- `state`: the full snapshot, sent on every (re)connect: session, capabilities, last 12 cards.
- `status`: status, mode, listening, messages.
- `cue`: a new card.
- `cue_update`: an AI result arrived, or the card was saved.
- `detail`: open a detail view.
- `nav`: previous, next, repeat.
- `toast`.
- `ended`, with the summary.
- `error`.

The client reconnects with backoff (0.5 s → 8 s). It queues at most 3 s of audio while connecting, and pings every 5 s to detect half-open sockets. With no client for 90 s, the server ends the session as `interrupted` ("session ended unexpectedly").

## Speech recognition

`EnergySegmenter` works in 20 ms hops with an adaptive noise floor:
- It closes an utterance after 0.6 s of silence, keeping a 0.25 s tail.
- It cuts monologues at the quietest point near 7 s.
- It ignores bursts with less than 0.35 s of voiced audio.

`WhisperLocalProvider` (faster-whisper, int8, CPU by default):
- **Final pass** on base.en, with the session glossary as `hotwords` and word timestamps. Words that start after the last voiced moment are discarded, because hotwords cause hallucinated terms in silence. Dangling low-probability words and trailing fillers are dropped too.
- **Interim pass** about once a second on tiny.en, over the last 4 s of the utterance in progress, on its own thread. Only exact, alias and abbreviation glossary hits from it are shown; it never shows guesses, unknown terms or commands.

Audio buffers are released as soon as a segment is transcribed. Nothing is written to disk.

`DeepgramProvider` streams the same frames to Deepgram's live API with `keyterm` prompts. It is optional and not exercised by the automated tests.

## Terminology engine (`backend/courtcue/engine`)

Deterministic, no I/O, so it is unit-tested without mocks.

1. **Normalise:** casefold, strip Latin diacritics; for Arabic, strip tashkeel and tatweel and unify أ/إ/آ→ا, ى→ي, ة→ه.
2. **Phrase match:** every headword, alias and expansion is indexed by its first token; the longest phrase wins.
3. **Abbreviations:** spelled forms compact to the abbreviation ("H B A one C" → `hba1c`). Two-letter abbreviations (MI, PE) count only when written in capitals or spelled letter by letter.
4. **Fuzzy repair:** for forms of 6+ characters, the best of edit similarity and a sound-alike key × 0.93. A repaired match is always `uncertain`.
5. **Sense choice:** senses of the same word are separate entries with context keywords. Same-sentence keywords weigh 0.8, older history 0.15, matching the session category +0.4, session glossary +0.2. A margin under 20 % → `uncertain`, with the other senses kept for "other meaning". Common words with a technical sense (`requires_context`: plant, consideration, bail) never surface without a supporting keyword.
6. **Confidence:** base(match type) × (0.4 + 0.6 × recogniser confidence) × context factor. Below 0.55 the hit is logged but not shown; below 0.8 it is shown with `?`.
7. **Duplicate suppression:** 45 s per term (90 s for unknown terms). The interpreter can still recall a term on purpose.
8. **Unknown terms:** clinical morphology (‑ectomy, ‑itis, ‑racetam, ‑mab…), Latin legal phrases, unexpanded acronyms, alphanumeric codes, and multi-word proper names (not people addressed with an honorific). Each comes with a human-readable reason. At most one is shown per utterance.

Lookup order for a term: **session glossary → interpreter's reusable "My verified terms" → AI explanation (labelled) → unrecognised (saved for review)**.

## AI fallback (`backend/courtcue/ai`)

`TermExplainer` is a protocol; `ClaudeExplainer` implements it with the Anthropic Python SDK:
- **Model:** `claude-sonnet-5-5` by default (`COURTCUE_CLAUDE_MODEL`), `effort: low`, adaptive thinking. `COURTCUE_CLAUDE_THINKING=off` sends Sonnet 5.5's `between_tools` mode; we measured no latency gain for these short lookups, so it is off by default.
- **Lens fit:** the prompt asks for a single target-language equivalent of at most four words, and the code keeps only the first rendering if alternatives slip through. Alternatives belong in `detail`.
- **Output:** forced into a JSON schema (`known`, `term`, `definition` ≤8 words, `detail`, `target_equivalent`, `pronunciation`, `confidence`, `caution`).
- **Fallbacks:** server-side refusal fallbacks are enabled, with automatic retry without them if the platform rejects the parameter.
- **Failures:** timeouts, rate limits, connection errors and refusals all degrade to `UNRECOGNISED TERM`, never to a guess.
- **When it's called:** results below 0.6 confidence are not shown. Lookups are asynchronous, so the glasses show "looking up…" immediately. Results are cached per term, with a cap of 40 lookups per session.

## Lens (`glasses/src/lens`)

- `model.ts` builds pure page specs (`idle`, `live`, `detail`, `actions`, `ended`) from app state. Rules:
  - Container IDs run 1..n, every container has a `zOrderIndex`, and exactly one captures events.
  - Inner height ≥ lines × 27 px (otherwise the firmware draws a scrollbar).
  - Text is fitted with Even Realities' `@evenrealities/pretext` metrics, and glyphs the firmware lacks are removed.
- `g2.ts` renders specs through the SDK:
  - The first page uses `createStartUpPageContainer` (falling back to rebuild after a WebView reload).
  - Structural changes use `rebuildPageContainer` (the contextual menu is re-declared each time).
  - Text uses `textContainerUpgrade`.
  - Images use `updateImageRawData`, strictly serialised, and each call has a 6 s timeout.
  - The latest page wins, so a slow link skips intermediate states.
- `script.ts` draws Arabic (or any text the firmware can't render) to a PNG tile with a bundled Noto Sans Arabic.
- `preview.ts` draws the same specs on a browser canvas for the companion's lens mirror.

## Display policy (`glasses/src/controller.ts`)

- One card at a time, each with a minimum dwell of 2.5 s. At most two cards wait in the queue; older ones stay in history.
- While browsing history or reading a detail view, new cards never take the screen; a "+N NEW" badge appears instead.
- Detail views close after 20 s, and history browsing returns to live after 15 s idle.
- Pause stops the glasses microphone locally before the server even replies.
- On foreground, the mic is re-armed and the socket reconnected (Android may suspend the WebView).
