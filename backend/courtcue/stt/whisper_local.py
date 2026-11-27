"""Local speech recognition with faster-whisper. No API key, no audio upload.

The session glossary is passed as `hotwords`, which biases Whisper towards
spelling "cholecystectomy" and "HbA1c" the way the glossary does. That single
step removes most of the misrecognitions the fuzzy matcher would otherwise
have to repair.
"""

from __future__ import annotations

import asyncio
import logging
import re
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from ..config import BACKEND_DIR, settings
from .base import RecognisedSegment, SttStream
from .segmenter import EnergySegmenter, Segment

log = logging.getLogger("courtcue.stt")

# Whisper invents these on silence or noise.
_HALLUCINATIONS = re.compile(
    r"^\W*(thank you( very much)?|thanks for watching|you|bye|okay|subtitles? by.*|please subscribe.*|\.+|♪+)\W*$",
    re.IGNORECASE,
)

# Whisper often appends a filler ("…control. and") when a segment ends in silence.
_TRAILING_FILLER = re.compile(r"[\s,]+(?:and|so|um|uh|er)\W*$", re.IGNORECASE)

_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="whisper")
_model = None
_model_error: str | None = None


def _load_model():
    global _model, _model_error
    if _model is not None or _model_error is not None:
        return _model
    try:
        from faster_whisper import WhisperModel

        root = BACKEND_DIR / "models"
        root.mkdir(exist_ok=True)
        log.info("Loading Whisper model %s (first run downloads it)…", settings.whisper_model)
        _model = WhisperModel(
            settings.whisper_model,
            device=settings.whisper_device,
            compute_type=settings.whisper_compute_type,
            download_root=str(root),
        )
    except Exception as e:  # pragma: no cover - depends on local install
        _model_error = f"{type(e).__name__}: {e}"
        log.error("Whisper unavailable: %s", _model_error)
    return _model


def _transcribe(
    pcm: np.ndarray, language: str, hotwords: str, speech_end_s: float | None = None
) -> tuple[str, float | None, list, str]:
    model = _load_model()
    if model is None:
        raise RuntimeError(_model_error or "Whisper model not loaded")
    audio = pcm.astype(np.float32) / 32768.0
    lang = None if language == "auto" else language
    if settings.whisper_model.endswith(".en"):
        lang = "en"
    segments, info = model.transcribe(
        audio,
        language=lang,
        beam_size=1,
        temperature=0.0,
        condition_on_previous_text=False,
        word_timestamps=True,
        vad_filter=False,
        hotwords=hotwords or None,
        no_speech_threshold=0.6,
    )
    kept: list = []
    for s in segments:
        if s.no_speech_prob > 0.6 and s.avg_logprob < -1.0:
            continue
        for w in s.words or []:
            # Glossary hotwords make Whisper "hear" terms in trailing silence
            # ("…control. HbA1c,"). Anything that starts after the last voiced
            # moment of the segment is a hallucination, not speech.
            if speech_end_s is not None and w.start > speech_end_s + 0.12:
                continue
            kept.append(w)
    # Low-probability words dangling at the very end are the same artefact.
    while kept and kept[-1].probability < 0.35:
        kept.pop()
    text = _TRAILING_FILLER.sub("", "".join(w.word for w in kept).strip())
    words = [(w.word.strip(), float(w.probability)) for w in kept]
    conf = float(np.mean([p for _, p in words])) if words else None
    return text, conf, words, getattr(info, "language", language) or language


class WhisperLocalProvider:
    name = "whisper_local"

    @property
    def available(self) -> bool:
        try:
            import faster_whisper  # noqa: F401
        except ImportError:
            return False
        return _model_error is None

    @property
    def unavailable_reason(self) -> str:
        try:
            import faster_whisper  # noqa: F401
        except ImportError:
            return "faster-whisper is not installed (pip install -r requirements-stt.txt)."
        return _model_error or ""

    async def warm_up(self) -> bool:
        loop = asyncio.get_running_loop()
        model = await loop.run_in_executor(_executor, _load_model)
        return model is not None

    async def open(self, on_segment, on_error, hotwords, language="en") -> SttStream:
        return _WhisperStream(on_segment, on_error, hotwords, language)


class _WhisperStream:
    def __init__(self, on_segment, on_error, hotwords: list[str], language: str):
        self._on_segment = on_segment
        self._on_error = on_error
        # Whisper's prompt window is small; the first ~60 glossary forms are plenty.
        self._hotwords = ", ".join(dict.fromkeys(h for h in hotwords if h))[:600]
        self._language = language
        self._seg = EnergySegmenter()
        self._pending: set[asyncio.Task] = set()
        self._closed = False

    async def feed(self, pcm: bytes, speaker_role: str = "unknown") -> None:
        if self._closed:
            return
        for seg in self._seg.push(pcm, speaker_role):
            self._submit(seg)

    async def flush(self) -> None:
        seg = self._seg.flush()
        if seg:
            self._submit(seg)
        if self._pending:
            await asyncio.gather(*self._pending, return_exceptions=True)

    async def close(self) -> None:
        await self.flush()
        self._closed = True

    def _submit(self, seg: Segment) -> None:
        task = asyncio.create_task(self._recognise(seg))
        self._pending.add(task)
        task.add_done_callback(self._pending.discard)

    async def _recognise(self, seg: Segment) -> None:
        loop = asyncio.get_running_loop()
        try:
            text, conf, words, lang = await loop.run_in_executor(
                _executor, _transcribe, seg.pcm, self._language, self._hotwords, seg.speech_end_offset_s
            )
        except Exception as e:
            await self._on_error(f"Speech recognition failed: {e}")
            return
        finally:
            seg.pcm = np.zeros(0, dtype=np.int16)  # drop the audio immediately
        if not text or _HALLUCINATIONS.match(text):
            return
        await self._on_segment(
            RecognisedSegment(text, seg.start_s, seg.end_s, conf, lang, words, seg.speaker_role)
        )
