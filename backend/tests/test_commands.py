"""Voice command intents must fire on purpose and never on ordinary speech."""

from __future__ import annotations

import pytest

from courtcue.engine import Intent, parse_command


@pytest.mark.parametrize(
    ("text", "intent"),
    [
        ("Court Cue, define last term.", Intent.DEFINE),
        ("court queue translate last term", Intent.TRANSLATE),
        ("CourtCue pronounce last term", Intent.PRONOUNCE),
        ("Court cue, save this term", Intent.SAVE),
        ("court cue show previous term", Intent.PREVIOUS),
        ("Court Q, repeat definition", Intent.REPEAT),
        ("Court cue, pause assistance", Intent.PAUSE),
        ("court cue resume assistance", Intent.RESUME),
        ("court cue, other meaning", Intent.CLARIFY),
        ("hey court cue, next", Intent.NEXT),
    ],
)
def test_wake_phrase_commands(text, intent):
    cmd = parse_command(text, "unknown")
    assert cmd is not None and cmd.intent == intent and cmd.via_wake_word


def test_wake_phrase_after_other_speech():
    text = "and the dose is five milligrams. Court cue, save this term"
    cmd = parse_command(text, "unknown")
    assert cmd and cmd.intent == Intent.SAVE
    assert text[: cmd.char_start].strip().endswith("milligrams.")


@pytest.mark.parametrize(
    "text",
    [
        "We need to save the patient's records",
        "Please define the scope of the contract",
        "Can we pause for a moment",
        "Court cue, what is the weather like",  # wake phrase but not a command
        "The next court date is in March",
    ],
)
def test_ordinary_speech_never_triggers(text):
    assert parse_command(text, "unknown") is None
    assert parse_command(text, "other") is None


def test_canonical_phrase_without_wake_word_only_from_wearer():
    assert parse_command("Save this term", "self").intent == Intent.SAVE
    assert parse_command("Save this term", "other") is None
    assert parse_command("Save this term", "unknown") is None
    assert parse_command("Define last term", "self").intent == Intent.DEFINE
