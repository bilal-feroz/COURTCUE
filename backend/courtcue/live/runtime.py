"""Live session runtime: audio in, cards out.

One `LiveSession` per interpreting session, shared by every connected client
(the glasses WebView, and optionally the desktop console as an observer).

Flow for live speech:
    glasses PCM frame → STT stream → finalised segment → voice command check
    → TerminologyEngine → card(s) → broadcast  (+ async AI lookup for unknowns)

Privacy behaviour enforced here, not just promised in the UI:
* audio is processed only while status == "live"; frames that arrive while
  paused are dropped before they reach the recogniser;
* audio is never written anywhere; the recogniser drops each segment's PCM
  as soon as it is transcribed;
* the transcript itself is not stored. Only term events are, plus a short
  snippet for unknown/saved terms when COURTCUE_KEEP_SNIPPETS is on.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import wave
from datetime import datetime, timezone

from fastapi import WebSocket

from ..ai import TermExplainer, TermQuery, make_explainer
from ..config import DATA_DIR, settings
from ..db import SessionLocal
from ..engine import Intent, TerminologyEngine, Utterance, parse_command
from ..engine.normalize import compact, tokenize
from ..models import DetectedTerm, InterpretingSession, SessionEvent, UnknownTerm
from ..samples import load_sample
from ..services.glossary import entries_for_session, hotwords
from ..stt import RecognisedSegment, make_provider
from .cards import apply_explanation, glossary_card, unknown_card

log = logging.getLogger("courtcue.live")

ROLE_CODES = {0: "unknown", 1: "self", 2: "other"}
RECONNECT_GRACE_S = 90.0
MAX_AI_LOOKUPS_PER_SESSION = 40
HISTORY_SENT_ON_RECONNECT = 12

_DEMO_SCRIPTS: dict | None = None


def demo_scripts() -> dict:
    global _DEMO_SCRIPTS
    if _DEMO_SCRIPTS is None:
        from ..samples import SAMPLES_DIR

        _DEMO_SCRIPTS = json.loads((SAMPLES_DIR / "demo_scripts.json").read_text(encoding="utf-8"))
    return _DEMO_SCRIPTS


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def snippet_around(text: str, surface: str, words: int = 6) -> str:
    toks = text.split()
    low = [t.lower().strip(".,;:!?\"'") for t in toks]
    first = surface.split()[0].lower() if surface.split() else ""
    try:
        i = low.index(first)
    except ValueError:
        i = 0
    return " ".join(toks[max(0, i - words) : i + words + len(surface.split())])[:240]


class LiveSession:
    def __init__(self, session_id: int, explainer: TermExplainer | None = None):
        self.id = session_id
        self.explainer = explainer or make_explainer()
        self.stt = make_provider()
        self.clients: set[WebSocket] = set()
        self.cues: list[dict] = []
        self.current_cue_id: int | None = None
        self.status = "ready"
        self.mode: str | None = None
        self.meta: dict = {}
        self.engine: TerminologyEngine | None = None
        self.hotwords: list[str] = []
        self.stt_stream = None
        self.stt_message = ""
        self.mic_on = False
        self.mic_source = "glasses"
        self.last_audio_at = 0.0
        self.started_mono: float | None = None
        self.live_since: float | None = None
        self.active_s = 0.0
        self.ai_lookups = 0
        self.ai_inflight: set[asyncio.Task] = set()
        self.unknown_cache: dict[str, object] = {}
        self.snippets: dict[int, str] = {}  # cue id → text, in memory only
        self.unknown_rows: dict[int, int] = {}  # cue id → UnknownTerm id
        self.demo_task: asyncio.Task | None = None
        self._watchdog: asyncio.Task | None = None
        self._grace_task: asyncio.Task | None = None
        self._lock = asyncio.Lock()
        self._load()

    # --- setup ------------------------------------------------------------

    def _load(self) -> None:
        with SessionLocal() as db:
            s = db.get(InterpretingSession, self.id)
            if not s:
                raise KeyError(self.id)
            self.meta = {
                "id": s.id, "name": s.name, "category": s.category, "source_lang": s.source_lang,
                "target_lang": s.target_lang, "density": s.density, "save_unknown": s.save_unknown,
                "use_ai": s.use_ai, "glossary_id": s.glossary_id,
            }
            self.status = s.status if s.status in ("ended", "interrupted") else "ready"
            self.mode = s.mode
            entries = entries_for_session(db, s)
            self.active_s = s.active_seconds or 0.0
            for d in s.detected_terms:
                if d.card.get("displayed", True):
                    self.cues.append({**d.card, "id": d.id, "saved": d.saved})
        self.engine = TerminologyEngine(
            entries, self.meta["category"], cooldown_s=settings.term_cooldown_s,
            min_display=settings.min_display_confidence,
        )
        self.hotwords = hotwords(entries)
        if self.cues:
            self.current_cue_id = self.cues[-1]["id"]

    def now_s(self) -> float:
        if self.started_mono is None:
            return self.active_s
        return time.monotonic() - self.started_mono

    def _active_seconds(self) -> float:
        extra = time.monotonic() - self.live_since if self.live_since else 0.0
        return self.active_s + extra

    @property
    def ai_ready(self) -> bool:
        return bool(self.meta.get("use_ai")) and self.explainer.available

    @property
    def listening(self) -> bool:
        """True only when audio is genuinely being processed right now."""
        if self.status != "live":
            return False
        if self.mode == "live_mic":
            return self.mic_on and (time.monotonic() - self.last_audio_at) < 2.5 and self.stt.available
        if self.mode == "typed":
            return False  # nothing is listening; text is typed in
        return self.demo_task is not None and not self.demo_task.done()

    def state(self) -> dict:
        return {
            "type": "state",
            "session": {**self.meta, "status": self.status, "mode": self.mode},
            "listening": self.listening,
            "mic_on": self.mic_on,
            "stt": {"provider": self.stt.name, "available": self.stt.available, "message": self.stt_message or self.stt.unavailable_reason},
            "ai": {"available": self.ai_ready, "provider": self.explainer.name},
            "glossary_size": self.engine.glossary_size if self.engine else 0,
            "cues": self.cues[-HISTORY_SENT_ON_RECONNECT:],
            "current_cue_id": self.current_cue_id,
        }

    def status_msg(self, message: str = "") -> dict:
        return {
            "type": "status", "status": self.status, "mode": self.mode, "listening": self.listening,
            "mic_on": self.mic_on, "message": message,
            "stt": {"provider": self.stt.name, "available": self.stt.available, "message": self.stt_message},
            "ai": {"available": self.ai_ready},
        }

    # --- clients ----------------------------------------------------------

    async def attach(self, ws: WebSocket) -> None:
        self.clients.add(ws)
        if self._grace_task:
            self._grace_task.cancel()
            self._grace_task = None
        # Push the full current state so a reconnecting client is never blank.
        await self._send(ws, self.state())

    async def detach(self, ws: WebSocket) -> None:
        self.clients.discard(ws)
        if not self.clients and self.status in ("live", "paused"):
            self._grace_task = asyncio.create_task(self._grace())

    async def _grace(self) -> None:
        try:
            await asyncio.sleep(RECONNECT_GRACE_S)
        except asyncio.CancelledError:
            return
        if not self.clients and self.status in ("live", "paused"):
            log.info("session %s: no client for %.0fs, ending as interrupted", self.id, RECONNECT_GRACE_S)
            await self.end(reason="interrupted")

    async def _send(self, ws: WebSocket, msg: dict) -> None:
        try:
            await ws.send_text(json.dumps(msg, ensure_ascii=False))
        except Exception:
            self.clients.discard(ws)

    async def broadcast(self, msg: dict) -> None:
        for ws in list(self.clients):
            await self._send(ws, msg)

    # --- lifecycle --------------------------------------------------------

    async def start(self, mode: str) -> None:
        if mode not in ("live_mic", "demo_script", "demo_audio", "typed"):
            raise ValueError(mode)
        if self.status in ("ended", "interrupted"):
            await self.broadcast({"type": "error", "message": "This session has ended. Start a new one."})
            return
        self.mode = mode
        if self.started_mono is None:
            self.started_mono = time.monotonic() - self.active_s
        self._set_status("live")
        self._event("started", {"mode": mode, "stt": self.stt.name})
        if mode == "demo_script":
            self._start_demo(self._run_script())
        elif mode == "demo_audio":
            self._start_demo(self._run_audio())
        elif mode == "live_mic" and (self._watchdog is None or self._watchdog.done()):
            self._watchdog = asyncio.create_task(self._watch_listening())
        await self.broadcast(self.status_msg(self._mode_message()))

    async def _watch_listening(self) -> None:
        """Tell observers when audio starts or stops actually arriving."""
        reported = self.listening
        try:
            while self.status in ("live", "paused", "ready"):
                await asyncio.sleep(1.0)
                now = self.listening
                if now != reported:
                    reported = now
                    if now:
                        message = "Listening"
                    elif self.status == "live":
                        message = "No audio arriving from the glasses"
                    else:
                        message = ""
                    await self.broadcast(self.status_msg(message))
        except asyncio.CancelledError:
            pass

    def _mode_message(self) -> str:
        return {
            "live_mic": "Live microphone",
            "demo_script": "Demo: scripted speech (no microphone)",
            "demo_audio": "Demo: recorded audio through live recognition",
            "typed": "Typed test input (no microphone)",
        }.get(self.mode or "", "")

    def _start_demo(self, coro) -> None:
        if self.demo_task and not self.demo_task.done():
            self.demo_task.cancel()
        self.demo_task = asyncio.create_task(coro)

    def _set_status(self, status: str) -> None:
        now = time.monotonic()
        if self.status == "live" and self.live_since is not None:
            self.active_s += now - self.live_since
            self.live_since = None
        self.status = status
        if status == "live":
            self.live_since = now
        with SessionLocal() as db:
            s = db.get(InterpretingSession, self.id)
            s.status = status
            s.mode = self.mode
            s.active_seconds = self.active_s
            if status == "live" and not s.started_at:
                s.started_at = _utcnow()
            if status in ("ended", "interrupted"):
                s.ended_at = _utcnow()
            db.commit()

    async def pause(self, via: str) -> None:
        if self.status != "live":
            return
        self._set_status("paused")
        await self._drop_stt()
        self._event("paused", {"via": via})
        await self.broadcast(self.status_msg("Paused: microphone off, nothing is processed"))

    async def resume(self, via: str) -> None:
        if self.status != "paused":
            return
        self._set_status("live")
        self._event("resumed", {"via": via})
        await self.broadcast(self.status_msg("Listening"))

    async def end(self, reason: str = "ended") -> dict:
        if self.demo_task and not self.demo_task.done():
            self.demo_task.cancel()
        if self._watchdog and not self._watchdog.done():
            self._watchdog.cancel()
        await self._drop_stt()
        if self.status not in ("ended", "interrupted"):
            self._set_status("interrupted" if reason == "interrupted" else "ended")
            self._event("ended", {"reason": reason, "repeats_suppressed": sum(self.engine.suppressor.repeat_counts.values())})
        for t in list(self.ai_inflight):
            t.cancel()
        summary = build_summary(self.id)
        await self.broadcast({"type": "ended", "reason": reason, "summary": summary})
        return summary

    async def _drop_stt(self) -> None:
        stream, self.stt_stream = self.stt_stream, None
        if stream is not None:
            # Close in the background; anything it finalises after this point is
            # ignored because status is no longer "live".
            asyncio.create_task(_quiet_close(stream))

    # --- inbound ----------------------------------------------------------

    async def handle_text(self, ws: WebSocket, raw: str) -> None:
        try:
            msg = json.loads(raw)
        except json.JSONDecodeError:
            return
        kind = msg.get("type")
        if kind == "ping":
            await self._send(ws, {"type": "pong", "t": msg.get("t")})
        elif kind == "start":
            await self.start(msg.get("mode", "live_mic"))
        elif kind == "pause":
            await self.pause(msg.get("via", "touch"))
        elif kind == "resume":
            await self.resume(msg.get("via", "touch"))
        elif kind == "end":
            await self.end()
        elif kind == "mic_state":
            self.mic_on = bool(msg.get("on"))
            self.mic_source = msg.get("source", "glasses")
            self._event("mic", {"on": self.mic_on, "source": self.mic_source})
            await self.broadcast(self.status_msg())
        elif kind == "command":
            try:
                intent = Intent(msg.get("intent"))
            except ValueError:
                return
            await self.run_command(intent, msg.get("cue_id"), msg.get("via", "touch"))
        elif kind == "typed":
            # Typed test input from the console. Labelled as such; never presented as speech.
            text = str(msg.get("text", ""))[:500]
            if text.strip() and self.status == "live":
                await self.process_segment(RecognisedSegment(text, 0, 0, None, speaker_role=msg.get("role", "other")), "typed")

    async def handle_audio(self, frame: bytes) -> None:
        if len(frame) < 3:
            return
        self.last_audio_at = time.monotonic()
        if self.status != "live" or self.mode != "live_mic":
            return  # paused or demo running: audio is discarded unprocessed
        role = ROLE_CODES.get(frame[0], "unknown")
        if self.stt_stream is None:
            if not self.stt.available:
                if not self.stt_message:
                    self.stt_message = self.stt.unavailable_reason or "Speech recognition unavailable"
                    await self.broadcast(self.status_msg(self.stt_message))
                return
            try:
                self.stt_stream = await self.stt.open(self._on_segment, self._on_stt_error, self.hotwords, self.meta["source_lang"])
                self.stt_message = ""
            except Exception as e:  # network down for a cloud provider, etc.
                self.stt_message = f"Speech recognition unavailable: {e}"
                await self.broadcast(self.status_msg(self.stt_message))
                return
        await self.stt_stream.feed(frame[1:], role)

    async def _on_segment(self, seg: RecognisedSegment) -> None:
        await self.process_segment(seg, "speech")

    async def _on_stt_error(self, message: str) -> None:
        self.stt_message = message
        self.stt_stream = None  # reopened on the next frame
        self._event("error", {"stt": message})
        await self.broadcast(self.status_msg(message))

    # --- the core ---------------------------------------------------------

    async def process_segment(self, seg: RecognisedSegment, source: str) -> None:
        if self.status != "live":
            return
        async with self._lock:
            text = seg.text
            if not seg.is_final:
                # Speech still in progress: early glossary cues only. Commands
                # and unknown terms wait for the final result.
                wake = parse_command(text, seg.speaker_role)
                early = text[: wake.char_start] if wake and wake.via_wake_word else ("" if wake else text)
                if early.strip():
                    await self._process_terms(early, seg, self.now_s(), source, interim=True)
                return
            cmd = parse_command(text, seg.speaker_role)
            term_text = text
            if cmd:
                term_text = text[: cmd.char_start] if cmd.via_wake_word else ""
            now = self.now_s()
            if term_text.strip():
                await self._process_terms(term_text, seg, now, source)
            if cmd:
                await self.run_command(cmd.intent, None, "voice")

    async def _process_terms(
        self, text: str, seg: RecognisedSegment, now: float, source: str, interim: bool = False
    ) -> None:
        tokens = tokenize(text)
        word_conf = None
        if seg.words and len(seg.words) == len(tokens):
            word_conf = [p for _, p in seg.words]
        utt = Utterance(text, now, now, seg.confidence, self.meta["source_lang"], seg.speaker_role, word_conf)
        result = self.engine.process(utt, interim=interim)
        target = self.meta["target_lang"]

        with SessionLocal() as db:
            new_cards: list[dict] = []
            for hit in result.hits:
                card = glossary_card(hit, target, now)
                row = self._detected(db, card, hit.entry.id, hit.surface, source)
                card["id"] = row.id
                self.snippets[row.id] = snippet_around(text, hit.surface)
                new_cards.append(card)
            for hit in result.low_confidence:
                card = glossary_card(hit, target, now)
                card["displayed"] = False
                self._detected(db, card, hit.entry.id, hit.surface, source)
            pending_lookups = []
            for cand in result.unknowns:
                lookup = self.ai_ready and self.ai_lookups < MAX_AI_LOOKUPS_PER_SESSION
                card = unknown_card(cand, target, now, lookup)
                row = self._detected(db, card, None, cand.surface, source)
                card["id"] = row.id
                snip = snippet_around(text, cand.surface)
                self.snippets[row.id] = snip
                if self.meta["save_unknown"]:
                    self.unknown_rows[row.id] = self._unknown_row(db, row.id, cand, snip).id
                new_cards.append(card)
                if lookup:
                    pending_lookups.append((card, cand.surface, cand.guessed_category, text))
            db.commit()

        for card in new_cards:
            self.cues.append(card)
            self.current_cue_id = card["id"]
            await self.broadcast({"type": "cue", "cue": card})
        for card, surface, category, sentence in pending_lookups:
            self._lookup(card, surface, category, sentence)

    def _detected(self, db, card: dict, entry_id: int | None, surface: str, source: str) -> DetectedTerm:
        row = DetectedTerm(
            session_id=self.id,
            glossary_term_id=entry_id,
            surface=surface[:200],
            term=card["term"][:200],
            match_type=card["match_type"],
            source={"glossary": "session_glossary", "reusable": "reusable_glossary"}.get(card["kind"], "none"),
            confidence=card["confidence"],
            uncertain=card["uncertain"],
            verification=card["verification"],
            offset_s=card["offset_s"],
            card={**card, "input": source},
        )
        db.add(row)
        db.flush()
        return row

    def _unknown_row(self, db, detected_id: int, cand, snippet: str) -> UnknownTerm:
        row = UnknownTerm(
            session_id=self.id,
            detected_term_id=detected_id,
            surface=cand.surface[:200],
            guessed_category=cand.guessed_category,
            reason=cand.reason[:120],
            snippet=snippet if settings.keep_context_snippets else None,
        )
        db.add(row)
        db.flush()
        return row

    # --- AI ---------------------------------------------------------------

    def _lookup(self, card: dict, surface: str, category: str, sentence: str) -> None:
        self.ai_lookups += 1
        task = asyncio.create_task(self._explain(card, surface, category, sentence))
        self.ai_inflight.add(task)
        task.add_done_callback(self.ai_inflight.discard)

    async def _explain(self, card: dict, surface: str, category: str, sentence: str) -> None:
        key = compact(surface)
        if key in self.unknown_cache:
            exp = self.unknown_cache[key]
        else:
            query = TermQuery(surface, sentence, self.meta["category"], self.meta["source_lang"], self.meta["target_lang"], category)
            try:
                exp = await asyncio.wait_for(self.explainer.explain(query), timeout=settings.ai_timeout_s + 2)
            except (asyncio.TimeoutError, Exception) as e:  # never let a lookup break the session
                log.warning("AI lookup failed for %r: %s", surface, e)
                exp = None
            self.unknown_cache[key] = exp
        apply_explanation(card, exp)
        with SessionLocal() as db:
            row = db.get(DetectedTerm, card["id"])
            if row:
                row.card = {**row.card, **card}
                # Claude may correct a misheard spelling (levitiracetam → levetiracetam).
                row.term = card["term"][:200]
                row.verification = card["verification"]
                row.source = "ai" if card["kind"] == "ai" else "none"
                row.confidence = card["confidence"]
            uid = self.unknown_rows.get(card["id"])
            if uid and exp is not None:
                u = db.get(UnknownTerm, uid)
                u.ai_definition = exp.definition if exp.known else ""
                u.ai_equivalent = exp.target_equivalent if exp.known else ""
                u.ai_pronunciation = exp.pronunciation if exp.known else ""
                u.ai_confidence = exp.confidence
                u.ai_model = exp.model
            db.commit()
        self._replace_cue(card)
        await self.broadcast({"type": "cue_update", "cue": card})

    def _replace_cue(self, card: dict) -> None:
        for i, c in enumerate(self.cues):
            if c["id"] == card["id"]:
                self.cues[i] = card
                return

    def _cue(self, cue_id: int | None) -> dict | None:
        if cue_id is None:
            cue_id = self.current_cue_id
        for c in reversed(self.cues):
            if c["id"] == cue_id:
                return c
        return None

    # --- commands ---------------------------------------------------------

    async def run_command(self, intent: Intent, cue_id: int | None, via: str) -> None:
        self._event("command", {"intent": intent.value, "via": via, "cue_id": cue_id})
        if intent == Intent.PAUSE:
            await self.pause(via)
            return
        if intent == Intent.RESUME:
            await self.resume(via)
            return
        cue = self._cue(cue_id)
        if intent in (Intent.PREVIOUS, Intent.NEXT, Intent.REPEAT):
            await self.broadcast({"type": "nav", "action": intent.value, "via": via})
            return
        if cue is None:
            await self.broadcast({"type": "toast", "text": "No term yet"})
            return
        self.current_cue_id = cue["id"]
        if intent == Intent.SAVE:
            await self._save(cue, via)
        elif intent == Intent.DEFINE:
            if cue["kind"] == "unknown" and self.ai_ready and compact(cue["term"]) not in self.unknown_cache:
                cue.update(kind="pending", label="NOT IN GLOSSARY", definition="Looking up…")
                await self.broadcast({"type": "cue_update", "cue": cue})
                self._lookup(cue, cue["term"], cue.get("category", ""), self.snippets.get(cue["id"], cue["term"]))
            await self.broadcast({"type": "detail", "cue_id": cue["id"], "view": "define", "via": via})
        elif intent == Intent.TRANSLATE:
            await self.broadcast({"type": "detail", "cue_id": cue["id"], "view": "translate", "via": via})
        elif intent == Intent.PRONOUNCE:
            await self.broadcast({"type": "detail", "cue_id": cue["id"], "view": "pronounce", "via": via})
        elif intent == Intent.CLARIFY:
            await self.broadcast({"type": "detail", "cue_id": cue["id"], "view": "clarify", "via": via})

    async def _save(self, cue: dict, via: str) -> None:
        cue["saved"] = True
        with SessionLocal() as db:
            row = db.get(DetectedTerm, cue["id"])
            if row:
                row.saved = True
                row.card = {**row.card, "saved": True}
                if settings.keep_context_snippets and not row.snippet:
                    row.snippet = self.snippets.get(cue["id"])
            if cue["kind"] in ("unknown", "pending", "ai"):
                uid = self.unknown_rows.get(cue["id"])
                if uid:
                    u = db.get(UnknownTerm, uid)
                    u.saved_by_user = True
                else:
                    u = UnknownTerm(
                        session_id=self.id, detected_term_id=cue["id"], surface=cue["heard"][:200],
                        guessed_category=cue.get("category", ""), reason=cue.get("reason", "")[:120],
                        saved_by_user=True,
                        ai_definition=cue["definition"] if cue["kind"] == "ai" else "",
                        ai_equivalent=cue["equivalent"] if cue["kind"] == "ai" else "",
                        snippet=self.snippets.get(cue["id"]) if settings.keep_context_snippets else None,
                    )
                    db.add(u)
                    db.flush()
                    self.unknown_rows[cue["id"]] = u.id
            db.commit()
        self._event("saved", {"cue_id": cue["id"], "term": cue["term"], "via": via})
        await self.broadcast({"type": "cue_update", "cue": cue})
        await self.broadcast({"type": "toast", "text": "Saved for review"})

    def _event(self, kind: str, data: dict) -> None:
        with SessionLocal() as db:
            db.add(SessionEvent(session_id=self.id, type=kind, data=data))
            db.commit()

    # --- demo modes -------------------------------------------------------

    def _demo_key(self) -> str:
        cat = self.meta.get("category", "medical")
        return cat if cat in demo_scripts() else "medical"

    async def _wait_active(self, target_s: float, t0: float) -> bool:
        """Sleep until `target_s` seconds of *live* time have passed since t0."""
        while True:
            if self.status in ("ended", "interrupted"):
                return False
            elapsed = self._active_seconds() - t0
            if self.status == "live" and elapsed >= target_s:
                return True
            await asyncio.sleep(0.1)

    async def _run_script(self) -> None:
        script = demo_scripts()[self._demo_key()]
        t0 = self._active_seconds()
        try:
            for line in script["lines"]:
                if not await self._wait_active(float(line["at"]), t0):
                    return
                seg = RecognisedSegment(line["text"], 0, 0, None, speaker_role=line.get("role", "other"))
                await self.broadcast({"type": "demo_line", "speaker": line.get("speaker", ""), "text": line["text"]})
                await self.process_segment(seg, "script")
            await self.broadcast(self.status_msg("Demo script finished"))
        except asyncio.CancelledError:
            pass

    async def _run_audio(self) -> None:
        path = DATA_DIR / "demo_audio" / f"{self._demo_key()}.wav"
        if not path.exists():
            await self.broadcast(self.status_msg(f"Demo audio missing: run backend/scripts/make_demo_audio.ps1 ({path.name})"))
            return
        if not self.stt.available:
            await self.broadcast(self.status_msg(f"Recorded-audio demo needs speech recognition: {self.stt.unavailable_reason}"))
            return
        stream = await self.stt.open(self._on_segment, self._on_stt_error, self.hotwords, self.meta["source_lang"])
        try:
            with wave.open(str(path), "rb") as w:
                t0 = self._active_seconds()
                sent = 0.0
                while True:
                    if not await self._wait_active(sent, t0):
                        return
                    data = w.readframes(1600)
                    if not data:
                        break
                    await stream.feed(data, "unknown")
                    sent += 0.1
            await stream.flush()
            await self.broadcast(self.status_msg("Demo audio finished"))
        except asyncio.CancelledError:
            pass
        finally:
            await _quiet_close(stream)


async def _quiet_close(stream) -> None:
    try:
        await stream.close()
    except Exception:
        pass


# --- summary ----------------------------------------------------------------

def build_summary(session_id: int) -> dict:
    with SessionLocal() as db:
        s = db.get(InterpretingSession, session_id)
        shown = [d for d in s.detected_terms if d.card.get("displayed", True)]
        hidden = [d for d in s.detected_terms if not d.card.get("displayed", True)]
        glossary = [d for d in shown if d.source in ("session_glossary", "reusable_glossary")]
        unknown = [d for d in shown if d.match_type == "unknown"]
        low = [d for d in s.detected_terms if d.match_type != "unknown" and (d.uncertain or not d.card.get("displayed", True))]
        saved = [d for d in s.detected_terms if d.saved]
        ended = next((e for e in reversed(s.events) if e.type == "ended"), None)

        def item(d: DetectedTerm) -> dict:
            return {
                "id": d.id, "term": d.term, "heard": d.surface, "match_type": d.match_type, "source": d.source,
                "confidence": round(d.confidence, 2), "uncertain": d.uncertain, "saved": d.saved,
                "offset_s": d.offset_s, "label": d.card.get("label", ""), "definition": d.card.get("definition", ""),
                "equivalent": d.card.get("equivalent", ""), "displayed": d.card.get("displayed", True),
                "input": d.card.get("input", "speech"),
            }

        wall = (s.ended_at - s.started_at).total_seconds() if s.started_at and s.ended_at else None
        return {
            "session_id": s.id, "name": s.name, "category": s.category, "status": s.status, "mode": s.mode,
            "duration_s": round(s.active_seconds or 0.0, 1),
            "wall_duration_s": round(wall, 1) if wall is not None else None,
            "counts": {
                "terms_detected": len(shown),
                "glossary_matches": len(glossary),
                "unknown_terms": len(unknown),
                "saved": len(saved),
                "low_confidence": len(low),
                "hidden_low_confidence": len(hidden),
                "repeats_suppressed": (ended.data or {}).get("repeats_suppressed", 0) if ended else 0,
            },
            "detected": [item(d) for d in shown],
            "unknown": [item(d) for d in unknown],
            "saved": [item(d) for d in saved],
            "low_confidence": [item(d) for d in low],
        }


# --- registry ---------------------------------------------------------------

_RUNTIMES: dict[int, LiveSession] = {}


def get_runtime(session_id: int) -> LiveSession:
    rt = _RUNTIMES.get(session_id)
    if rt is None:
        rt = LiveSession(session_id)
        _RUNTIMES[session_id] = rt
    return rt


def drop_runtime(session_id: int) -> None:
    rt = _RUNTIMES.pop(session_id, None)
    if rt and rt.demo_task and not rt.demo_task.done():
        rt.demo_task.cancel()


def sample_session_name(key: str) -> str:
    return load_sample(key)["session_name"]
