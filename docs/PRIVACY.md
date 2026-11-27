# Privacy and data retention

COURTCUE is used in hospitals, courts and closed-door meetings. These rules are enforced in code, not only stated here.

## Listening

- **Explicit start.** The microphone opens only after a tap on *Start listening* (phone) or *TAP to start listening (microphone on)* (glasses). A URL or a demo link can never open it.
- **Visible state.** The lens status line always says what is happening: `● LISTENING`, `○ MIC ON · NO AUDIO YET`, `■ PAUSED · MIC OFF`, `△ OFFLINE · RECONNECTING`, `▶ DEMO · …`. `● LISTENING` is lit only when microphone frames are actually reaching a working recogniser.
- **Pause means off.** Long-press, the menu or *"Court Cue, pause assistance"* calls `audioControl(false)` on the glasses. The server also drops any frame that arrives while paused, before it reaches the recogniser. Resuming needs a deliberate touch.
- **Disclosure.** Before a live session the phone asks the interpreter to confirm they will tell participants that terminology assistance is active.

## Storage

| Data | Stored? |
|---|---|
| Raw audio | **Never.** Held in memory per phrase, released right after recognition. |
| Transcript | **Never.** There is no transcript table. Recognised text is matched and discarded. |
| Detected term events | Yes: term, what the recogniser heard (the term span only), time offset, confidence, the card shown. |
| Context snippet | Only for unknown terms and terms the interpreter saves: at most about a dozen words around the term. `COURTCUE_KEEP_SNIPPETS=false` disables this. |
| Session events | Start, pause, resume, end, commands used. |
| Glossaries | Yes, until you delete them. |

## What leaves the backend

| Destination | When | What |
|---|---|---|
| Nowhere | Default (local faster-whisper, no AI key) | — |
| Anthropic (Claude API) | `ANTHROPIC_API_KEY` set **and** the session has AI explanations on **and** an unknown term is detected | The unknown term, the one sentence it appeared in, the session category and the language pair |
| Deepgram | Only if `COURTCUE_STT_PROVIDER=deepgram` | Live session audio, for recognition |
| Google Sheets | Only when you import a glossary from a sheet link | A GET request for that sheet's CSV export |

## Deletion

- One session: *Review → Delete this session's data* (cascades to its term events, unknown terms and events).
- Everything: *Privacy & settings → Delete all session data*. Glossaries are kept.
- Both are permanent.

## Encryption

Traffic is encrypted only when the backend is served over HTTPS/WSS. A LAN demo over plain HTTP is not encrypted, and the app does not claim otherwise.

## Scope

COURTCUE provides terminology support. It does not give medical or legal advice and makes no decisions. Sample Arabic equivalents are working renderings marked *unverified*, not official or legally authoritative translations. AI explanations are always marked *AI · unverified*.
