"""Cards: exactly what the lens is told to show, plus what the detail view needs.

Every card carries an explicit `kind` and `label` so the glasses never have to
guess provenance:

    glossary  → "GLOSSARY"               (session glossary)
    reusable  → "MY TERMS"               (interpreter's verified terms)
    pending   → "NOT IN GLOSSARY"        (AI lookup in flight)
    ai        → "NOT IN GLOSSARY · AI"   (Claude explanation, unverified)
    unknown   → "UNRECOGNISED TERM"      (no reliable explanation)
"""

from __future__ import annotations

from ..ai.base import Explanation
from ..engine.types import TermHit, TermSource, UnknownCandidate

LABELS = {
    "glossary": "GLOSSARY",
    "reusable": "MY TERMS",
    "pending": "NOT IN GLOSSARY",
    "ai": "NOT IN GLOSSARY · AI",
    "unknown": "UNRECOGNISED TERM",
}


def glossary_card(hit: TermHit, target_lang: str, offset_s: float) -> dict:
    e = hit.entry
    kind = "glossary" if e.origin == TermSource.SESSION_GLOSSARY else "reusable"
    definition = e.definition
    expansion = ""
    if e.abbreviation and hit.match_type.value == "abbreviation" and e.abbreviation.lower() != e.term.lower():
        expansion = f"{e.abbreviation} = {e.term}"
    elif e.expansion and e.abbreviation:
        expansion = f"{e.abbreviation} = {e.expansion}"
    return {
        "kind": kind,
        "label": LABELS[kind],
        "term": e.term,
        "heard": hit.surface,
        "equivalent": e.target_equivalent,
        "target_lang": target_lang,
        "definition": definition,
        "detail": e.long_definition or e.definition,
        "pronunciation": e.pronunciation,
        "category": e.category,
        "expansion": expansion,
        "context_note": e.context,
        "source": e.source,
        "verification": e.verification,
        "match_type": hit.match_type.value,
        "confidence": hit.confidence,
        "uncertain": hit.uncertain,
        "why_uncertain": _why_uncertain(hit),
        "alternatives": [
            {"definition": a.definition, "equivalent": a.target_equivalent, "category": a.category}
            for a in hit.alternatives
        ],
        "offset_s": round(offset_s, 1),
        "saved": False,
        "reason": "",
        "caution": "",
    }


def _why_uncertain(hit: TermHit) -> str:
    if not hit.uncertain:
        return ""
    if hit.match_type.value == "fuzzy":
        return f"Heard “{hit.surface}”; closest glossary match."
    if hit.alternatives and hit.reason:
        return "Another sense also fits; say “Court Cue, other meaning”."
    return "Low recognition confidence."


def unknown_card(cand: UnknownCandidate, target_lang: str, offset_s: float, lookup: bool) -> dict:
    kind = "pending" if lookup else "unknown"
    return {
        "kind": kind,
        "label": LABELS[kind],
        "term": cand.surface,
        "heard": cand.surface,
        "equivalent": "",
        "target_lang": target_lang,
        # Never a definition here: only the engine's stated reason.
        "definition": "Looking up…" if lookup else _possible(cand),
        "detail": "",
        "pronunciation": "",
        "category": cand.guessed_category,
        "expansion": "",
        "context_note": "",
        "source": "",
        "verification": "none",
        "match_type": "unknown",
        "confidence": round(cand.priority, 2),
        "uncertain": True,
        "why_uncertain": "Not in your glossary.",
        "alternatives": [],
        "offset_s": round(offset_s, 1),
        "saved": False,
        "reason": cand.reason,
        "caution": "",
    }


def _possible(cand: UnknownCandidate) -> str:
    if cand.guessed_category in ("medication", "procedure or test", "condition"):
        return f"Possible {cand.guessed_category} (name pattern)"
    if cand.guessed_category == "legal term (Latin)":
        return "Latin legal phrase"
    if cand.guessed_category == "abbreviation":
        return "Unexpanded abbreviation"
    return "Not in glossary"


def apply_explanation(card: dict, exp: Explanation | None, min_confidence: float = 0.6) -> dict:
    """Upgrade a pending card with an AI explanation, or settle it as unrecognised."""
    if exp and exp.known and exp.definition and exp.confidence >= min_confidence:
        card.update(
            kind="ai",
            label=LABELS["ai"],
            term=exp.term or card["term"],
            equivalent=exp.target_equivalent,
            definition=exp.definition,
            detail=exp.detail or exp.definition,
            pronunciation=exp.pronunciation,
            category=exp.category or card["category"],
            source=f"AI explanation ({exp.model}) · not verified",
            verification="ai_unverified",
            confidence=round(exp.confidence, 2),
            caution=exp.caution,
            why_uncertain="AI explanation, not from your glossary. Verify before relying on it.",
        )
    else:
        card.update(kind="unknown", label=LABELS["unknown"], definition=_possible_from_card(card))
        # Claude's advice when it can't identify a term ("likely misheard; ask
        # the speaker to spell it") is useful to the interpreter: keep it.
        card["caution"] = exp.caution if exp else ""
        if exp is None:
            card["source"] = "No explanation available (AI off, offline or timed out)"
        else:
            card["source"] = "AI could not identify this term reliably"
    return card


def _possible_from_card(card: dict) -> str:
    cat = card.get("category", "")
    if cat in ("medication", "procedure or test", "condition"):
        return f"Possible {cat} (name pattern)"
    if cat == "legal term (Latin)":
        return "Latin legal phrase"
    if cat == "abbreviation":
        return "Unexpanded abbreviation"
    return "Save for review?"
