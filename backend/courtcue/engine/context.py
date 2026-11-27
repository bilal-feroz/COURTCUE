"""Pick the right sense of a matched term from the surrounding speech.

"Discharge" in a ward round means leaving hospital; next to "wound" it means
fluid; in a bankruptcy hearing it means release from a debt. Each sense is its
own glossary entry with context keywords. We score senses on:

* keywords heard in the recent context window,
* whether the entry's glossary matches the session category,
* session glossary over the interpreter's reusable glossary.

If two senses score close together we keep the best one but mark the hit
uncertain, so the lens shows "?" instead of a confident wrong answer.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from .normalize import normalize_phrase
from .types import TermEntry, TermSource


class ContextWindow:
    """Rolling window of recent normalised tokens (across utterances)."""

    def __init__(self, max_tokens: int = 60):
        self._tokens: deque[str] = deque(maxlen=max_tokens)

    def extend(self, norms: list[str]) -> None:
        self._tokens.extend(norms)

    def tokens(self, extra: list[str] | None = None) -> set[str]:
        out = set(self._tokens)
        if extra:
            out.update(extra)
        return out

    def clear(self) -> None:
        self._tokens.clear()


@dataclass(slots=True)
class SenseChoice:
    entry: TermEntry
    alternatives: list[TermEntry]
    context_factor: float  # multiplies confidence
    ambiguous: bool
    keyword_hits: int
    reason: str


def _keyword_hits(entry: TermEntry, window: set[str]) -> int:
    hits = 0
    for kw in entry.context_keywords:
        toks = normalize_phrase(kw)
        if toks and all(t in window for t in toks):
            hits += 1
    return hits


def choose_sense(
    candidates: list[TermEntry], current: set[str], window: set[str], session_domain: str
) -> SenseChoice:
    """`current` is the utterance being processed; `window` is recent history.

    Words in the same sentence are far stronger evidence than words from a
    minute ago, so they weigh roughly five times as much.
    """
    scored: list[tuple[float, int, TermEntry]] = []
    for entry in candidates:
        near = _keyword_hits(entry, current)
        far = max(0, _keyword_hits(entry, window | current) - near)
        hits = near + far
        score = 1.0 + 0.8 * min(near, 3) + 0.15 * min(far, 3)
        if entry.domain == session_domain:
            score += 0.4
        if entry.origin == TermSource.SESSION_GLOSSARY:
            score += 0.2
        if entry.requires_context and hits == 0:
            score *= 0.4
        scored.append((score, hits, entry))
    scored.sort(key=lambda s: s[0], reverse=True)
    best_score, best_hits, best = scored[0]
    alternatives = [e for _, _, e in scored[1:]]

    ambiguous = False
    factor = 1.0
    reason = ""
    if len(scored) > 1:
        second = scored[1][0]
        margin = (best_score - second) / best_score
        if margin < 0.2:
            ambiguous = True
            factor = 0.8
            reason = "two senses fit this context"
        else:
            reason = "sense chosen from context"
    if best.requires_context and best_hits == 0:
        # A common word ("plant", "consideration") with nothing around it that
        # signals the technical sense: don't put it on the lens.
        factor = min(factor, 0.5)
        reason = "no supporting context for technical sense"
    return SenseChoice(best, alternatives, factor, ambiguous, best_hits, reason)
