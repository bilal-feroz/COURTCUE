"""Deepgram streaming recognition (optional cloud provider).

Streams the same 16 kHz PCM frames to Deepgram's live endpoint and passes the
session glossary as `keyterm` prompts. Use it when the backend runs on
hardware too slow for local Whisper.

Status: written against Deepgram's documented live-streaming API. It is not
exercised by this repository's automated tests because they never call paid
services; verify it with your own key before relying on it.
"""

from __future__ import annotations

import asyncio
import json
import logging
from urllib.parse import urlencode

from ..config import settings
from .base import RecognisedSegment, SttStream

log = logging.getLogger("courtcue.stt")

DEEPGRAM_URL = "wss://api.deepgram.com/v1/listen"


class DeepgramProvider:
    name = "deepgram"

    @property
    def available(self) -> bool:
        return bool(settings.deepgram_api_key)

    @property
    def unavailable_reason(self) -> str:
        return "" if self.available else "DEEPGRAM_API_KEY is not set."

    async def open(self, on_segment, on_error, hotwords, language="en") -> SttStream:
        stream = _DeepgramStream(on_segment, on_error, hotwords, language)
        await stream.connect()
        return stream


class _DeepgramStream:
    def __init__(self, on_segment, on_error, hotwords: list[str], language: str):
        self._on_segment = on_segment
        self._on_error = on_error
        self._hotwords = list(dict.fromkeys(h for h in hotwords if h))[:50]
        self._language = language
        self._ws = None
        self._reader: asyncio.Task | None = None
        self._keepalive: asyncio.Task | None = None
        self._last_audio = 0.0

    async def connect(self) -> None:
        from websockets.asyncio.client import connect

        params = [
            ("model", settings.deepgram_model),
            ("encoding", "linear16"),
            ("sample_rate", "16000"),
            ("channels", "1"),
            ("punctuate", "true"),
            ("smart_format", "true"),
            ("interim_results", "false"),
            ("endpointing", "500"),
            ("language", "multi" if self._language == "auto" else self._language),
        ]
        params += [("keyterm", h) for h in self._hotwords]
        url = f"{DEEPGRAM_URL}?{urlencode(params)}"
        self._ws = await connect(url, additional_headers={"Authorization": f"Token {settings.deepgram_api_key}"})
        self._reader = asyncio.create_task(self._read())
        self._keepalive = asyncio.create_task(self._keep_alive())

    async def _read(self) -> None:
        try:
            async for raw in self._ws:
                msg = json.loads(raw)
                if msg.get("type") != "Results" or not msg.get("is_final"):
                    continue
                alt = (msg.get("channel", {}).get("alternatives") or [{}])[0]
                text = (alt.get("transcript") or "").strip()
                if not text:
                    continue
                start = float(msg.get("start", 0.0))
                words = [(w.get("punctuated_word") or w.get("word", ""), float(w.get("confidence", 0))) for w in alt.get("words", [])]
                await self._on_segment(
                    RecognisedSegment(
                        text=text,
                        start_s=start,
                        end_s=start + float(msg.get("duration", 0.0)),
                        confidence=float(alt.get("confidence", 0.0)) or None,
                        language=self._language,
                        words=words,
                    )
                )
        except Exception as e:
            await self._on_error(f"Deepgram stream closed: {e}")

    async def _keep_alive(self) -> None:
        # Deepgram closes idle streams; keep it open while the interpreter pauses.
        loop = asyncio.get_running_loop()
        while True:
            await asyncio.sleep(4)
            if self._ws and loop.time() - self._last_audio > 4:
                try:
                    await self._ws.send(json.dumps({"type": "KeepAlive"}))
                except Exception:
                    return

    async def feed(self, pcm: bytes, speaker_role: str = "unknown") -> None:
        if self._ws:
            self._last_audio = asyncio.get_running_loop().time()
            await self._ws.send(pcm)

    async def flush(self) -> None:
        if self._ws:
            await self._ws.send(json.dumps({"type": "Finalize"}))

    async def close(self) -> None:
        if self._keepalive:
            self._keepalive.cancel()
        if self._ws:
            try:
                await self._ws.send(json.dumps({"type": "CloseStream"}))
                await asyncio.wait_for(self._reader, timeout=2) if self._reader else None
            except Exception:
                pass
            await self._ws.close()
            self._ws = None
