"""Find glossary matches in a token stream.

Three passes, most reliable first. Each pass only looks at tokens the earlier
passes left uncovered:

1. Phrase match on normalised tokens (headword, aliases, expansion, one-word
   abbreviations). Longest phrase wins.
2. Abbreviation compaction: "H B A one C" / "Hb A1c" → "hba1c". Only exact
   equality with a known abbreviation counts.
3. Fuzzy repair for recogniser errors ("cola cystectomy" → cholecystectomy),
   restricted to long, distinctive glossary forms and high similarity.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .index import GlossaryIndex, PhraseKey
from .lexicon import DIGIT_WORDS, STOPWORDS
from .normalize import Token
from .types import MatchType, TermEntry


@dataclass(slots=True)
class RawMatch:
    span: tuple[int, int]
    match_type: MatchType
    candidates: list[TermEntry]
    similarity: float = 1.0
    keys: list[PhraseKey] = field(default_factory=list)


def similarity(a: str, b: str) -> float:
    """1 - normalised Levenshtein distance."""
    if a == b:
        return 1.0
    la, lb = len(a), len(b)
    if not la or not lb:
        return 0.0
    if la < lb:
        a, b, la, lb = b, a, lb, la
    prev = list(range(lb + 1))
    for i in range(1, la + 1):
        cur = [i] + [0] * lb
        ca = a[i - 1]
        for j in range(1, lb + 1):
            cost = 0 if ca == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
        prev = cur
    return 1.0 - prev[lb] / la


_PHONETIC_RULES: tuple[tuple[str, str], ...] = (
    ("ph", "f"), ("ch", "k"), ("ck", "k"), ("qu", "kw"), ("q", "k"), ("x", "ks"),
    ("ce", "se"), ("ci", "si"), ("cy", "si"), ("c", "k"), ("z", "s"), ("y", "i"),
    ("th", "t"), ("gh", "g"), ("rh", "r"),
)


def phonetic_key(word: str) -> str:
    """Rough sound-alike key for Latin-script words.

    Recognisers spell unfamiliar words the way they sound: "cholecystectomy"
    comes back as "colosystectomy". Collapsing spelling variants and vowel
    colour lets the matcher see they are the same word. Non-Latin text is
    returned unchanged.
    """
    if not word.isascii():
        return word
    w = word.lower()
    for a, b in _PHONETIC_RULES:
        w = w.replace(a, b)
    out: list[str] = []
    for ch in w:
        c = "a" if ch in "aeiou" else ch
        if not out or out[-1] != c:
            out.append(c)
    return "".join(out)


def sound_alike(a: str, b: str) -> float:
    """Best of spelling similarity and (discounted) sound-alike similarity."""
    raw = similarity(a, b)
    if raw >= 0.999:
        return raw
    return max(raw, similarity(phonetic_key(a), phonetic_key(b)) * 0.93)


def _unique_entries(keys: list[PhraseKey]) -> list[TermEntry]:
    seen: set[int] = set()
    out: list[TermEntry] = []
    for k in keys:
        if id(k.entry) not in seen:
            seen.add(id(k.entry))
            out.append(k.entry)
    return out


def find_matches(tokens: list[Token], index: GlossaryIndex) -> list[RawMatch]:
    covered = [False] * len(tokens)
    matches: list[RawMatch] = []
    matches += _phrase_pass(tokens, index, covered)
    matches += _abbreviation_pass(tokens, index, covered)
    matches += _fuzzy_pass(tokens, index, covered)
    matches.sort(key=lambda m: m.span[0])
    return matches


def _phrase_pass(tokens: list[Token], index: GlossaryIndex, covered: list[bool]) -> list[RawMatch]:
    out: list[RawMatch] = []
    i, n = 0, len(tokens)
    while i < n:
        best_len = 0
        best: list[PhraseKey] = []
        for key in index.by_first.get(tokens[i].norm, ()):
            k = len(key.tokens)
            if k < best_len or i + k > n:
                continue
            if all(tokens[i + j].norm == key.tokens[j] for j in range(k)):
                if k > best_len:
                    best_len, best = k, [key]
                else:
                    best.append(key)
        if best:
            kind = MatchType.EXACT if any(b.kind == MatchType.EXACT for b in best) else best[0].kind
            out.append(RawMatch((i, i + best_len), kind, _unique_entries(best), 1.0, best))
            for j in range(i, i + best_len):
                covered[j] = True
            i += best_len
        else:
            i += 1
    return out


def _abbr_piece(tok: Token) -> str | None:
    """A token that can be part of a spelled-out abbreviation, as compact text."""
    if tok.norm in DIGIT_WORDS:
        return DIGIT_WORDS[tok.norm]
    if len(tok.norm) == 1 or any(c.isdigit() for c in tok.norm) or (tok.is_upper and len(tok.norm) <= 4):
        return tok.norm
    if len(tok.norm) <= 2:  # "hb", "dv"
        return tok.norm
    return None


def _abbreviation_pass(tokens: list[Token], index: GlossaryIndex, covered: list[bool]) -> list[RawMatch]:
    out: list[RawMatch] = []
    if not index.abbreviations:
        return out
    i, n = 0, len(tokens)
    while i < n:
        if covered[i]:
            i += 1
            continue
        found: tuple[int, list[TermEntry]] | None = None
        pieces: list[str] = []
        spelled = True
        for w in range(1, 7):
            j = i + w - 1
            if j >= n or covered[j]:
                break
            piece = _abbr_piece(tokens[j])
            if piece is None:
                break
            pieces.append(piece)
            spelled = spelled and (len(tokens[j].norm) == 1 or tokens[j].norm in DIGIT_WORDS)
            key = "".join(pieces)
            entries = index.abbreviations.get(key)
            if not entries:
                continue
            if len(key) <= 2:
                # Two-letter abbreviations collide with ordinary words, so accept
                # them only when said letter by letter or written in capitals.
                ok = (w >= 2 and spelled) or (w == 1 and tokens[i].is_upper)
                if not ok:
                    continue
            elif w == 1 and not (tokens[i].is_upper or any(c.isdigit() for c in tokens[i].norm)):
                # Lower-case single words were already tried by the phrase pass.
                continue
            found = (w, entries)
        if found:
            w, entries = found
            out.append(RawMatch((i, i + w), MatchType.ABBREVIATION, list(entries), 0.97))
            for j in range(i, i + w):
                covered[j] = True
            i += w
        else:
            i += 1
    return out


def _fuzzy_pass(tokens: list[Token], index: GlossaryIndex, covered: list[bool]) -> list[RawMatch]:
    out: list[RawMatch] = []
    if not index.fuzzy_keys:
        return out
    n = len(tokens)
    max_w = min(4, index.max_len + 1)
    i = 0
    while i < n:
        if covered[i] or tokens[i].norm in STOPWORDS:
            i += 1
            continue
        best: tuple[float, int, PhraseKey] | None = None
        for w in range(1, max_w + 1):
            j = i + w
            if j > n or any(covered[i:j]):
                break
            if tokens[j - 1].norm in STOPWORDS:
                continue
            joined = "".join(t.norm for t in tokens[i:j])
            if len(joined) < 6:
                continue
            threshold = 0.84 if len(joined) >= 10 else 0.88
            for key in index.fuzzy_keys:
                if abs(len(key.tokens) - w) > 1:
                    continue
                kj = key.joined
                if abs(len(kj) - len(joined)) > max(2, int(0.25 * len(kj))):
                    continue
                sim = sound_alike(joined, kj)
                if sim >= threshold and (best is None or sim > best[0]):
                    best = (sim, w, key)
        if best:
            sim, w, key = best
            if sim >= 0.999:
                # Same letters, different spacing ("anti coagulant"): as good as exact.
                mtype = key.kind if key.kind != MatchType.ABBREVIATION else MatchType.ABBREVIATION
            else:
                mtype = MatchType.FUZZY
            same = [k for k in index.fuzzy_keys if k.joined == key.joined]
            out.append(RawMatch((i, i + w), mtype, _unique_entries(same), sim, same))
            for j in range(i, i + w):
                covered[j] = True
            i += w
        else:
            i += 1
    return out
