"""Provider-neutral interface for explaining an out-of-glossary term."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(slots=True)
class TermQuery:
    surface: str  # the span as recognised, e.g. "levetiracetam"
    sentence: str  # ONLY the sentence it appeared in; never the conversation
    domain: str  # medical | legal | conference | general
    source_lang: str = "en"
    target_lang: str = "ar"
    guessed_category: str = ""  # from the engine's pattern check


@dataclass(slots=True)
class Explanation:
    known: bool  # False = the model could not reliably identify the term
    term: str = ""
    category: str = ""
    definition: str = ""  # lens text, about eight words
    detail: str = ""  # one or two sentences for the detail view
    target_equivalent: str = ""
    pronunciation: str = ""
    confidence: float = 0.0
    caution: str = ""
    model: str = ""
    latency_ms: int = 0
    extra: dict = field(default_factory=dict)


class TermExplainer(Protocol):
    name: str

    @property
    def available(self) -> bool: ...

    async def explain(self, query: TermQuery) -> Explanation | None:
        """Return an explanation, a `known=False` result, or None on failure/timeout."""
        ...


class NullExplainer:
    """Used when AI is disabled or no key is configured. Never invents anything."""

    name = "none"

    @property
    def available(self) -> bool:
        return False

    async def explain(self, query: TermQuery) -> Explanation | None:
        return None
