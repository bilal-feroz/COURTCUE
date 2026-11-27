"""Plain data types shared by the engine. No ORM, no I/O: easy to test."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class MatchType(str, Enum):
    EXACT = "exact"
    ALIAS = "alias"
    ABBREVIATION = "abbreviation"
    FUZZY = "fuzzy"
    UNKNOWN = "unknown"


class TermSource(str, Enum):
    SESSION_GLOSSARY = "session_glossary"
    REUSABLE_GLOSSARY = "reusable_glossary"
    AI = "ai"
    NONE = "none"


@dataclass(slots=True)
class TermEntry:
    """One glossary sense. Two senses of 'discharge' are two entries."""

    id: int
    term: str
    target_equivalent: str = ""
    definition: str = ""
    long_definition: str = ""
    pronunciation: str = ""
    category: str = ""
    context: str = ""
    abbreviation: str = ""
    expansion: str = ""
    aliases: list[str] = field(default_factory=list)
    context_keywords: list[str] = field(default_factory=list)
    requires_context: bool = False
    verification: str = "unverified"
    source: str = ""
    origin: TermSource = TermSource.SESSION_GLOSSARY
    domain: str = "general"  # category of the glossary it came from


@dataclass(slots=True)
class Utterance:
    """A finalised chunk of recognised speech."""

    text: str
    start_s: float = 0.0  # seconds since session start
    end_s: float = 0.0
    confidence: float | None = None  # 0..1 from the recogniser, if it reports one
    language: str = "en"
    speaker_role: str = "unknown"  # self | other | unknown (from the G2 audio algorithm)
    word_confidences: list[float] | None = None  # aligned to engine tokens when available


@dataclass(slots=True)
class Sense:
    entry: TermEntry
    score: float


@dataclass(slots=True)
class TermHit:
    """A glossary match after sense selection and confidence scoring."""

    entry: TermEntry
    surface: str
    match_type: MatchType
    confidence: float
    uncertain: bool
    token_span: tuple[int, int]  # [start, end) token indices
    alternatives: list[TermEntry] = field(default_factory=list)
    reason: str = ""


@dataclass(slots=True)
class UnknownCandidate:
    surface: str
    guessed_category: str
    reason: str
    priority: float
    token_span: tuple[int, int]


@dataclass(slots=True)
class EngineResult:
    hits: list[TermHit] = field(default_factory=list)  # to display
    low_confidence: list[TermHit] = field(default_factory=list)  # logged, not displayed
    suppressed: list[TermHit] = field(default_factory=list)  # repeats within cooldown
    unknowns: list[UnknownCandidate] = field(default_factory=list)
    suppressed_unknowns: list[UnknownCandidate] = field(default_factory=list)
