"""Script-aware text normalisation and tokenisation.

The engine is language-pair agnostic: everything it compares goes through
`normalize_token`, which folds case and Latin diacritics, and for Arabic strips
tashkeel/tatweel and unifies letter variants that speech recognisers and
glossary authors spell differently (أ/إ/آ → ا, ى → ي, ة → ه).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

_ARABIC_DIACRITICS = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")
_ARABIC_FOLD = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه", "ؤ": "و", "ئ": "ي"})
_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
# A token is a run of letters/digits; apostrophes inside words are kept so
# "patient's" stays one token. Hyphens split, so "anti-coagulant" and
# "anticoagulant" are reconciled by the fuzzy/compact matchers.
_TOKEN_RE = re.compile(r"[^\W_]+(?:['’][^\W_]+)*", re.UNICODE)


def has_arabic(text: str) -> bool:
    return any("؀" <= ch <= "ۿ" for ch in text)


def _strip_latin_marks(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch) or "؀" <= ch <= "ۿ")


def normalize_token(token: str) -> str:
    t = token.translate(_ARABIC_DIGITS)
    if has_arabic(t):
        t = _ARABIC_DIACRITICS.sub("", t).translate(_ARABIC_FOLD)
        # The definite article is often attached; keep both forms reachable by
        # leaving it in place here and letting aliases cover "ال" variants.
        return t
    t = _strip_latin_marks(t).casefold()
    return t.replace("’", "'")


@dataclass(frozen=True, slots=True)
class Token:
    raw: str  # as produced by the recogniser
    norm: str  # normalised form used for matching
    start: int  # character offsets into the utterance
    end: int
    index: int  # position in the token list

    @property
    def is_upper(self) -> bool:
        letters = [c for c in self.raw if c.isalpha()]
        return bool(letters) and all(c.isupper() for c in letters)

    @property
    def is_capitalised(self) -> bool:
        return bool(self.raw) and self.raw[0].isupper()


def tokenize(text: str) -> list[Token]:
    tokens: list[Token] = []
    for i, m in enumerate(_TOKEN_RE.finditer(text)):
        raw = m.group(0)
        tokens.append(Token(raw=raw, norm=normalize_token(raw), start=m.start(), end=m.end(), index=i))
    return tokens


def normalize_phrase(text: str) -> tuple[str, ...]:
    """Normalised token tuple for a glossary phrase."""
    return tuple(t.norm for t in tokenize(text))


def compact(text: str) -> str:
    """Letters and digits only, normalised: 'Hb-A1c' → 'hba1c'."""
    return "".join(normalize_phrase(text))
