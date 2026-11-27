"""TerminologyEngine: one finalised utterance in, the cards worth showing out.

Deterministic and synchronous. No network, no model calls, so a glossary hit
is on the lens within milliseconds of the recogniser finalising the phrase.
Anything that needs AI (explaining an unknown term) is decided here but
executed by the live runtime, asynchronously, so the glasses never wait on it.
"""

from __future__ import annotations

from .context import ContextWindow, choose_sense
from .index import GlossaryIndex
from .matcher import find_matches
from .normalize import Token, compact, tokenize
from .suppress import DuplicateSuppressor
from .types import EngineResult, MatchType, TermEntry, TermHit, UnknownCandidate, Utterance
from .unknown import DISPLAY_THRESHOLD, find_unknowns

BASE_CONFIDENCE = {
    MatchType.EXACT: 0.97,
    MatchType.ALIAS: 0.94,
    MatchType.ABBREVIATION: 0.95,
    MatchType.FUZZY: 0.92,  # multiplied by string similarity
}


class TerminologyEngine:
    def __init__(
        self,
        entries: list[TermEntry],
        session_domain: str = "general",
        cooldown_s: float = 45.0,
        min_display: float = 0.55,
        uncertain_below: float = 0.8,
        max_unknowns_per_utterance: int = 1,
    ):
        self.index = GlossaryIndex(entries)
        self.domain = session_domain
        self.min_display = min_display
        self.uncertain_below = uncertain_below
        self.max_unknowns = max_unknowns_per_utterance
        self.window = ContextWindow()
        self.suppressor = DuplicateSuppressor(cooldown_s)
        # Unknown terms are noisier, so they cool down for longer.
        self.unknown_suppressor = DuplicateSuppressor(cooldown_s * 2)
        self.quiet_unknowns: list[UnknownCandidate] = []
        self._interim_shown: set[int] = set()

    @property
    def glossary_size(self) -> int:
        return len(self.index)

    def process(self, utt: Utterance, interim: bool = False) -> EngineResult:
        """Process one utterance.

        `interim=True` is for speech still in progress: only confident exact,
        alias and abbreviation hits are returned (no fuzzy guesses, no unknown
        terms, context history untouched), so an early cue is never a guess.
        The final pass then skips those terms silently instead of counting
        them as repeats.
        """
        result = EngineResult()
        tokens = tokenize(utt.text)
        if not tokens:
            return result
        now = utt.end_s or utt.start_s
        norms = [t.norm for t in tokens]
        current = set(norms)
        window = self.window.tokens()

        covered = [False] * len(tokens)
        seen: set[int] = set()
        for m in find_matches(tokens, self.index):
            for j in range(*m.span):
                covered[j] = True
            choice = choose_sense(m.candidates, current, window, self.domain)
            base = BASE_CONFIDENCE.get(m.match_type, 0.9)
            if m.match_type in (MatchType.FUZZY, MatchType.ABBREVIATION):
                base *= m.similarity
            conf = round(base * self._asr_factor(utt, tokens, m.span) * choice.context_factor, 3)
            hit = TermHit(
                entry=choice.entry,
                surface=_surface(utt.text, tokens, m.span),
                match_type=m.match_type,
                confidence=conf,
                # A repaired misrecognition is a guess, however plausible: say so.
                uncertain=choice.ambiguous
                or conf < self.uncertain_below
                or (m.match_type == MatchType.FUZZY and m.similarity < 0.95),
                token_span=m.span,
                alternatives=choice.alternatives,
                reason=choice.reason,
            )
            if choice.entry.id in seen:
                continue
            seen.add(choice.entry.id)
            if interim:
                if m.match_type == MatchType.FUZZY or hit.uncertain or conf < self.min_display:
                    continue
                if self.suppressor.allow(f"g:{choice.entry.id}", now):
                    self._interim_shown.add(choice.entry.id)
                    result.hits.append(hit)
                continue
            if choice.entry.id in self._interim_shown:
                continue  # already on the lens from the interim pass
            if conf < self.min_display:
                result.low_confidence.append(hit)
            elif not self.suppressor.allow(f"g:{choice.entry.id}", now):
                result.suppressed.append(hit)
            else:
                result.hits.append(hit)

        if interim:
            return result
        self._interim_shown.clear()
        candidates = find_unknowns(utt.text, tokens, covered, self.domain)
        candidates.sort(key=lambda c: c.priority, reverse=True)
        shown = 0
        for cand in candidates:
            key = "u:" + compact(cand.surface)
            if cand.priority < DISPLAY_THRESHOLD or shown >= self.max_unknowns:
                self.quiet_unknowns.append(cand)
                continue
            if not self.unknown_suppressor.allow(key, now):
                result.suppressed_unknowns.append(cand)
                continue
            result.unknowns.append(cand)
            shown += 1

        self.window.extend(norms)
        return result

    def release(self, entry_id: int) -> None:
        """Let a term show again immediately (the interpreter asked for it)."""
        self.suppressor.forget(f"g:{entry_id}")

    @staticmethod
    def _asr_factor(utt: Utterance, tokens: list[Token], span: tuple[int, int]) -> float:
        conf = utt.confidence
        if utt.word_confidences and len(utt.word_confidences) == len(tokens):
            conf = min(utt.word_confidences[span[0] : span[1]])
        if conf is None:
            return 1.0
        conf = max(0.0, min(1.0, conf))
        return 0.4 + 0.6 * conf


def _surface(text: str, tokens: list[Token], span: tuple[int, int]) -> str:
    return text[tokens[span[0]].start : tokens[span[1] - 1].end]
