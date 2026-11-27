"""Voice command intents.

An interpreter is talking almost all the time, so commands must never fire on
ordinary speech. Two ways in:

1. Wake phrase anywhere in the utterance: "Court Cue, define last term".
   Recognisers render the name many ways ("court queue", "CourtCue"), so the
   wake pattern is tolerant, and everything after it must be a short command.
2. Without the wake phrase, only when the G2 audio algorithm classified the
   speech as the wearer's own ("self") *and* the whole utterance is one of the
   canonical command phrases. Speech from the other party never triggers this.

Pause is deliberately one-way by voice: pausing turns the microphone off, so
resuming is a touch or ring gesture. That is the privacy-correct behaviour.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from .normalize import normalize_phrase


class Intent(str, Enum):
    DEFINE = "define"
    TRANSLATE = "translate"
    PRONOUNCE = "pronounce"
    SAVE = "save"
    PREVIOUS = "previous"
    NEXT = "next"
    REPEAT = "repeat"
    CLARIFY = "clarify"
    PAUSE = "pause"
    RESUME = "resume"


@dataclass(frozen=True, slots=True)
class Command:
    intent: Intent
    via_wake_word: bool
    char_start: int  # where the command begins in the utterance text


_WAKE = re.compile(
    r"\b(?:hey\s+|ok(?:ay)?\s+)?(?:court|cort|caught|quart)[\s-]*(?:cue|queue|q|kyu|cute|cues)\b|\bcourtcue\b|\bcourtq\b",
    re.IGNORECASE,
)

_FILLER = r"(?:\s+(?:the|that|this|last|latest|current|term|word|one|please|again|it|definition|now))*"
_PATTERNS: list[tuple[Intent, re.Pattern[str]]] = [
    (Intent.DEFINE, re.compile(r"^(?:define|definition|explain|meaning|what does (?:it|that) mean)" + _FILLER + r"$")),
    (Intent.TRANSLATE, re.compile(r"^(?:translate|translation|equivalent|in arabic|arabic)" + _FILLER + r"$")),
    (Intent.PRONOUNCE, re.compile(r"^(?:pronounce|pronunciation|how (?:do you|to) (?:say|pronounce))" + _FILLER + r"$")),
    (Intent.SAVE, re.compile(r"^(?:save|flag|keep|bookmark|mark)" + _FILLER + r"(?:\s+for review)?$")),
    (Intent.PREVIOUS, re.compile(r"^(?:show\s+)?(?:previous|go back|back|before that)" + _FILLER + r"$")),
    (Intent.NEXT, re.compile(r"^(?:show\s+)?(?:next|forward)" + _FILLER + r"$")),
    (Intent.REPEAT, re.compile(r"^(?:repeat|say again|show again)" + _FILLER + r"$")),
    (Intent.CLARIFY, re.compile(r"^(?:clarify|other (?:meaning|sense)s?|alternatives?)" + _FILLER + r"$")),
    (Intent.PAUSE, re.compile(r"^(?:pause|stop listening|mute)(?:\s+(?:assistance|listening|cues?|now|please))*$")),
    (Intent.RESUME, re.compile(r"^(?:resume|start listening|unmute)(?:\s+(?:assistance|listening|cues?|now|please))*$")),
]

# Exact phrases accepted without the wake word (wearer's own speech only).
CANONICAL = {
    "define last term": Intent.DEFINE,
    "translate last term": Intent.TRANSLATE,
    "pronounce last term": Intent.PRONOUNCE,
    "save this term": Intent.SAVE,
    "save that term": Intent.SAVE,
    "show previous term": Intent.PREVIOUS,
    "repeat definition": Intent.REPEAT,
    "pause assistance": Intent.PAUSE,
}


_TRAILING_FILLER = re.compile(r"(?:\s+(?:and|so|um|uh|er|okay|ok|thanks|thank you))+$")


def _norm(text: str) -> str:
    # Recognisers often tack a filler onto the end of a short utterance.
    return _TRAILING_FILLER.sub("", " ".join(normalize_phrase(text)))


def parse_command(text: str, speaker_role: str = "unknown") -> Command | None:
    m = _WAKE.search(text)
    if m:
        rest = _norm(text[m.end() :])
        if rest:
            for intent, pattern in _PATTERNS:
                if pattern.match(rest):
                    return Command(intent, True, m.start())
        return None
    if speaker_role == "self":
        whole = _norm(text)
        intent = CANONICAL.get(whole)
        if intent:
            return Command(intent, False, 0)
    return None
