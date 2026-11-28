"""Turning AI answers into lens cards: never upgrade a guess, keep useful advice."""

from __future__ import annotations

from courtcue.ai.base import Explanation
from courtcue.engine.types import UnknownCandidate
from courtcue.live.cards import apply_explanation, unknown_card


def pending():
    cand = UnknownCandidate("Soaker Tailment", "name or organisation", "unfamiliar proper name", 0.62, (5, 7))
    return unknown_card(cand, "ar", 12.0, lookup=True)


def test_not_known_answer_stays_unrecognised_but_keeps_the_advice():
    exp = Explanation(known=False, confidence=0.05, caution="Likely misheard; ask speaker to repeat or spell it", model="m")
    card = apply_explanation(pending(), exp)
    assert card["kind"] == "unknown" and card["label"] == "UNRECOGNISED TERM"
    assert card["caution"].startswith("Likely misheard")
    assert card["equivalent"] == ""


def test_low_confidence_answer_is_not_shown_as_a_definition():
    exp = Explanation(known=True, term="Curtailment", definition="Reducing output", confidence=0.4, model="m")
    card = apply_explanation(pending(), exp)
    assert card["kind"] == "unknown" and card["definition"] != "Reducing output"


def test_confident_answer_becomes_labelled_ai_card_with_corrected_spelling():
    exp = Explanation(known=True, term="levetiracetam", definition="Anti-seizure medicine", target_equivalent="ليفيتيراسيتام",
                      confidence=0.96, model="claude-sonnet-5-5")
    cand = UnknownCandidate("levitiracetam", "medication", "'-racetam' is a medication name pattern", 0.9, (4, 5))
    card = apply_explanation(unknown_card(cand, "ar", 40.0, lookup=True), exp)
    assert card["kind"] == "ai" and card["label"] == "NOT IN GLOSSARY · AI"
    assert card["term"] == "levetiracetam" and card["heard"] == "levitiracetam"
    assert card["verification"] == "ai_unverified" and "not verified" in card["source"]


def test_no_answer_offline():
    card = apply_explanation(pending(), None)
    assert card["kind"] == "unknown" and "AI off, offline or timed out" in card["source"]
