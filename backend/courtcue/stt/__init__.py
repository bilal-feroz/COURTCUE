"""Speech-to-text providers (pluggable)."""

from __future__ import annotations

from ..config import settings
from .base import NullProvider, RecognisedSegment, SttProvider, SttStream

__all__ = ["NullProvider", "RecognisedSegment", "SttProvider", "SttStream", "make_provider"]

_provider: SttProvider | None = None


def make_provider() -> SttProvider:
    global _provider
    if _provider is not None:
        return _provider
    name = settings.stt_provider.strip().lower()
    if name == "whisper_local":
        from .whisper_local import WhisperLocalProvider

        _provider = WhisperLocalProvider()
    elif name == "deepgram":
        from .deepgram import DeepgramProvider

        _provider = DeepgramProvider()
    else:
        _provider = NullProvider()
    return _provider
