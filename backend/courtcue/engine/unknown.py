"""Spot terminology that is *not* in any glossary.

This is the interesting case: "The patient was prescribed levetiracetam" when
nobody put levetiracetam in the glossary. We never invent a definition here;
we only decide that a span is probably a term worth flagging, and why
("-racetam is a medication name pattern"). Explaining it is a separate,
clearly-labelled step (see courtcue.ai).
"""

from __future__ import annotations

from .lexicon import COMMON_ACRONYMS, DOMAIN_HINTS, LEGAL_PHRASES, MEDICAL_PATTERNS, STOPWORDS
from .normalize import Token, normalize_phrase
from .types import UnknownCandidate

_LEGAL_INDEX: dict[str, list[tuple[str, ...]]] = {}
for _phrase in LEGAL_PHRASES:
    _toks = normalize_phrase(_phrase)
    _LEGAL_INDEX.setdefault(_toks[0], []).append(_toks)
for _v in _LEGAL_INDEX.values():
    _v.sort(key=len, reverse=True)

HONORIFICS = frozenset("mr mrs ms miss dr doctor sheikh sheikha judge justice professor prof sir madam".split())
DISPLAY_THRESHOLD = 0.6


def _sentence_start(text: str, tok: Token) -> bool:
    before = text[: tok.start].rstrip()
    return not before or before[-1] in ".?!:;\"“"


def find_unknowns(
    text: str, tokens: list[Token], covered: list[bool], session_domain: str
) -> list[UnknownCandidate]:
    out: list[UnknownCandidate] = []
    n = len(tokens)
    domain_bonus = 0.1
    mixed_case = any(c.isupper() for c in text) and any(c.islower() for c in text)
    i = 0
    while i < n:
        if covered[i]:
            i += 1
            continue
        tok = tokens[i]

        # Legal Latin / law-French phrases.
        legal = None
        for phrase in _LEGAL_INDEX.get(tok.norm, ()):
            k = len(phrase)
            if i + k <= n and not any(covered[i : i + k]) and all(tokens[i + j].norm == phrase[j] for j in range(k)):
                legal = k
                break
        if legal:
            surface = text[tok.start : tokens[i + legal - 1].end]
            prio = 0.85 + (domain_bonus if session_domain == "legal" else 0)
            out.append(UnknownCandidate(surface, "legal term (Latin)", "Latin legal phrase", prio, (i, i + legal)))
            i += legal
            continue

        norm = tok.norm
        if norm in STOPWORDS:
            i += 1
            continue

        # Clinical morphology: -ectomy, -itis, -racetam, -mab…
        clinical = _clinical_pattern(norm)
        if clinical:
            label, suffix = clinical
            prio = 0.8 + (domain_bonus if session_domain == "medical" else 0)
            reason = f"'-{suffix}' is a {label} name pattern"
            out.append(UnknownCandidate(tok.raw, label, reason, prio, (i, i + 1)))
            i += 1
            continue

        # Acronyms the glossary doesn't know ("SCADA", "ICU", "LCOE").
        letters = [c for c in tok.raw if c.isalpha()]
        if tok.is_upper and 2 <= len(tok.raw) <= 6 and len(letters) >= 2 and norm not in COMMON_ACRONYMS:
            prio = 0.65 if len(letters) >= 3 else 0.45
            out.append(UnknownCandidate(tok.raw, "abbreviation", "unexpanded abbreviation", prio, (i, i + 1)))
            i += 1
            continue

        # Model numbers and alphanumeric codes ("H100", "Gen3").
        if len(norm) >= 3 and any(c.isdigit() for c in norm) and any(c.isalpha() for c in norm):
            out.append(UnknownCandidate(tok.raw, "technical code", "alphanumeric technical name", 0.55, (i, i + 1)))
            i += 1
            continue

        # Named entities: runs of capitalised words mid-sentence.
        if mixed_case and tok.is_capitalised and not _sentence_start(text, tok):
            j = i
            while j < n and j - i < 4 and not covered[j] and tokens[j].is_capitalised and tokens[j].norm not in STOPWORDS:
                j += 1
            if j > i:
                prev = tokens[i - 1].norm if i > 0 else ""
                surface = text[tok.start : tokens[j - 1].end]
                if prev in HONORIFICS:
                    i = j  # a person being addressed or named: not terminology
                    continue
                prio = 0.62 if j - i >= 2 else 0.45
                out.append(UnknownCandidate(surface, "name or organisation", "unfamiliar proper name", prio, (i, j)))
                i = j
                continue
        i += 1

    hints = DOMAIN_HINTS.get(session_domain, frozenset())
    if hints and any(t.norm in hints for t in tokens):
        for c in out:
            c.priority = min(1.0, c.priority + 0.02)
    return out


def _clinical_pattern(norm: str) -> tuple[str, str] | None:
    if len(norm) < 8 or not norm.isalpha():
        return None
    for pattern, label in MEDICAL_PATTERNS:
        m = pattern.match(norm)
        if m:
            return label, m.group(m.lastindex or 0)
    return None
