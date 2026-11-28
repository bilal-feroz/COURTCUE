# DoraHacks submission text

**Name:** COURTCUE

**Tagline:** Terminology cues for interpreters on Even G2: the right term, its Arabic equivalent and a five-word definition, without looking away.

**Track:** 04 · AI Assistants & Work. Claude explains out-of-glossary terms, always labelled unverified; glossaries import from Google Sheets.

## Problem

Medical, legal and conference interpreters work in real time. One unfamiliar term ("cholecystectomy", "habeas corpus", "levelised cost of energy") can derail an interpretation. Checking a phone or a paper glossary means looking away and missing the next sentence. The UAE's multilingual hospitals, courts and conferences run on this work every day.

## Who it is for

Professional interpreters, starting with English → Arabic, in hospitals, courts, arbitration and conferences. The architecture is language-pair agnostic (Urdu and Hindi render through the same image path).

## How it works

- The G2 microphone streams to the interpreter's own COURTCUE server.
- Local speech recognition is biased toward the session glossary.
- A deterministic terminology engine matches glossary terms, spelled abbreviations and misheard terms, picks the right sense from context, suppresses repeats, and spots unknown terms with a stated reason.
- The lens shows one card at a time: term, Arabic equivalent (drawn as an image, since the firmware font has no Arabic), short definition and provenance.
- Unknown terms are explained by Claude, labelled AI · unverified, or saved as unrecognised; COURTCUE never invents a definition.

The interpreter acts with a tap, a swipe, the R1 ring, the contextual menu or a wake-phrase voice command ("Court Cue, save this term"). After the session they verify unknown terms, which become part of their reusable glossary.

## Read and write

Read: one card, a few words, provenance always visible. Write: save, define, translate, pronounce, other meaning, pause. Each is one gesture or a short phrase; pause turns the microphone off.

## Safety and privacy

- Explicit start and an honest listening indicator.
- Pause stops the microphone on the glasses and the server drops late frames.
- No audio and no transcript are stored; only term events and ≤12-word snippets for unknown or saved terms.
- Delete per session or everything.
- AI output is always labelled unverified.
- Sample Arabic equivalents are marked unverified, not official translations.

## Business potential

Interpreting agencies, hospitals, courts and event organisers already prepare per-client glossaries; COURTCUE puts them on the lens.
- **Model:** a per-interpreter subscription, plus institutional licences with shared verified glossaries and a self-hosted backend, so audio stays on the customer's network.
- **Next step:** a pilot with practising medical and court interpreters, measuring missed-term rates with and without the lens.

## Status

Verified in the official Even Hub simulator:
- lens, input and the real microphone path;
- recorded-audio demos through real recognition: 28/29 glossary terms cued;
- live Claude Sonnet 5.5 explanations shown on the lens; an invented drug name correctly came back as "not known";
- 80 automated backend tests.

Not yet run on G2 hardware.

## Feature requests for Even Realities (optional, up to 5)

1. **Arabic and other right-to-left / Indic glyphs in the firmware font, with shaping.** We draw Arabic into image tiles, which costs Bluetooth bandwidth and can't wrap like text.
2. **A larger or bolder text style for text containers.** One font size makes a headline (the term) and a body (the definition) hard to tell apart at a glance.
3. **An optional on-phone streaming speech recogniser in the SDK, with custom vocabulary.** It would cut latency and keep audio on the phone.
4. **Timestamps on `audioEvent` frames**, to measure end-to-end latency and align recognised words precisely.
5. **A subtle "new information" signal** (e.g. a brief brightness pulse of a container) that doesn't require redrawing the page.
