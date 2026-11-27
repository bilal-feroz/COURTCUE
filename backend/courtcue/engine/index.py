"""Glossary index: the fast, deterministic path.

Every phrase form of every entry (term, aliases, expansion) is indexed as a
normalised token tuple keyed by its first token, so matching an utterance is a
dictionary probe per token. Abbreviations are indexed by their compact form
("hba1c") so spelled-out speech ("H B A one C") can be reconciled.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from .normalize import compact, normalize_phrase
from .types import MatchType, TermEntry, TermSource


@dataclass(frozen=True, slots=True)
class PhraseKey:
    tokens: tuple[str, ...]
    entry: TermEntry
    kind: MatchType  # EXACT for the headword, ALIAS for aliases/expansion

    @property
    def joined(self) -> str:
        return "".join(self.tokens)


class GlossaryIndex:
    def __init__(self, entries: list[TermEntry]):
        self.entries = list(entries)
        self.by_first: dict[str, list[PhraseKey]] = defaultdict(list)
        self.abbreviations: dict[str, list[TermEntry]] = defaultdict(list)
        self.fuzzy_keys: list[PhraseKey] = []
        self.max_len = 1
        for entry in self.entries:
            self._add(entry)
        # Longest phrases first so "deep vein thrombosis" beats "thrombosis".
        for keys in self.by_first.values():
            keys.sort(key=lambda k: (-len(k.tokens), k.kind != MatchType.EXACT, _origin_rank(k.entry)))

    def _add(self, entry: TermEntry) -> None:
        forms: list[tuple[str, MatchType]] = [(entry.term, MatchType.EXACT)]
        forms += [(a, MatchType.ALIAS) for a in entry.aliases if a.strip()]
        if entry.expansion.strip():
            forms.append((entry.expansion, MatchType.ALIAS))
        seen: set[tuple[str, ...]] = set()
        for text, kind in forms:
            toks = normalize_phrase(text)
            if not toks or toks in seen:
                continue
            seen.add(toks)
            key = PhraseKey(toks, entry, kind)
            self.by_first[toks[0]].append(key)
            self.max_len = max(self.max_len, len(toks))
            # Fuzzy repair only makes sense for long, distinctive forms.
            if len(key.joined) >= 6:
                self.fuzzy_keys.append(key)
        abbr = compact(entry.abbreviation) if entry.abbreviation else ""
        if abbr:
            self.abbreviations[abbr].append(entry)
            if len(abbr) > 2:
                # Mixed-case abbreviations ("HbA1c") are spoken as one word too.
                key = PhraseKey((abbr,), entry, MatchType.ABBREVIATION)
                self.by_first[abbr].append(key)

    def __len__(self) -> int:
        return len(self.entries)


def _origin_rank(entry: TermEntry) -> int:
    # Session glossary outranks the interpreter's reusable glossary.
    return 0 if entry.origin == TermSource.SESSION_GLOSSARY else 1
