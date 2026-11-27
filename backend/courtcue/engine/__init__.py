"""Deterministic terminology engine (no I/O)."""

from .commands import Command, Intent, parse_command
from .engine import TerminologyEngine
from .types import EngineResult, MatchType, TermEntry, TermHit, TermSource, UnknownCandidate, Utterance

__all__ = [
    "Command",
    "EngineResult",
    "Intent",
    "MatchType",
    "TermEntry",
    "TermHit",
    "TermSource",
    "TerminologyEngine",
    "UnknownCandidate",
    "Utterance",
    "parse_command",
]
