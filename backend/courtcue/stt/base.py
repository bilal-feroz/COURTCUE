"""Speech-to-text provider interface.

The G2 delivers PCM s16le, 16 kHz, mono, in ~100 ms frames. Providers turn
that into finalised `RecognisedSegment`s. Audio is held in memory only for
the segment being recognised and is discarded right after; nothing is written
to disk.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Protocol

SAMPLE_RATE = 16_000
BYTES_PER_SAMPLE = 2


@dataclass(slots=True)
class RecognisedSegment:
    text: str
    start_s: float  # relative to the stream start
    end_s: float
    confidence: float | None = None
    language: str = "en"
    words: list[tuple[str, float]] = field(default_factory=list)  # (word, probability)
    speaker_role: str = "unknown"
    # Interim results cover speech still in progress; they may be revised by
    # the final result and are only used for exact glossary hits.
    is_final: bool = True


SegmentCallback = Callable[[RecognisedSegment], Awaitable[None]]
ErrorCallback = Callable[[str], Awaitable[None]]


class SttStream(Protocol):
    async def feed(self, pcm: bytes, speaker_role: str = "unknown") -> None: ...

    async def flush(self) -> None:
        """Finalise whatever is buffered (used on pause/stop)."""
        ...

    async def close(self) -> None: ...


class SttProvider(Protocol):
    name: str

    @property
    def available(self) -> bool: ...

    @property
    def unavailable_reason(self) -> str: ...

    async def open(
        self,
        on_segment: SegmentCallback,
        on_error: ErrorCallback,
        hotwords: list[str],
        language: str = "en",
    ) -> SttStream: ...


class NullStream:
    async def feed(self, pcm: bytes, speaker_role: str = "unknown") -> None:
        return None

    async def flush(self) -> None:
        return None

    async def close(self) -> None:
        return None


class NullProvider:
    name = "none"

    def __init__(self, reason: str = "Speech recognition is turned off (COURTCUE_STT_PROVIDER=none)."):
        self._reason = reason

    @property
    def available(self) -> bool:
        return False

    @property
    def unavailable_reason(self) -> str:
        return self._reason

    async def open(self, on_segment, on_error, hotwords, language="en") -> SttStream:
        return NullStream()
