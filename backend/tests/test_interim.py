"""Interim (mid-sentence) recognition: early exact cues, no guesses, no double counting."""

from __future__ import annotations

import numpy as np

from courtcue.engine import MatchType, TerminologyEngine, Utterance
from courtcue.samples import entries_from_sample
from courtcue.stt.segmenter import EnergySegmenter


def engine() -> TerminologyEngine:
    return TerminologyEngine(entries_from_sample("medical"), "medical")


def test_interim_shows_exact_hit_and_final_does_not_repeat_it():
    e = engine()
    early = e.process(Utterance("We will start an anticoagulant", 1, 1), interim=True)
    assert [h.entry.term for h in early.hits] == ["Anticoagulant"]
    final = e.process(Utterance("We will start an anticoagulant to stop new clots forming.", 2, 2))
    assert final.hits == [] and final.suppressed == []  # not counted as a repeat
    assert e.suppressor.repeat_counts == {}


def test_interim_never_shows_fuzzy_guesses_or_unknowns():
    e = engine()
    r = e.process(Utterance("they recommend a cola cystectomy and levetiracetam", 1, 1), interim=True)
    assert r.hits == [] and r.unknowns == []
    final = e.process(Utterance("they recommend a cola cystectomy and levetiracetam", 2, 2))
    assert [h.match_type for h in final.hits] == [MatchType.FUZZY]
    assert [u.surface for u in final.unknowns] == ["levetiracetam"]


def test_interim_does_not_move_the_context_window():
    e = engine()
    e.process(Utterance("the wound has some fluid", 1, 1), interim=True)
    assert e.window.tokens() == set()


def _tone(seconds: float, amp: int = 6000) -> bytes:
    t = np.arange(int(16000 * seconds)) / 16000
    return (amp * np.sin(2 * np.pi * 220 * t)).astype("<i2").tobytes()


def test_segmenter_snapshot_only_during_speech():
    seg = EnergySegmenter()
    seg.push(b"\x00\x00" * 8000)  # 0.5 s silence
    assert seg.snapshot() is None
    seg.push(_tone(1.5))
    snap = seg.snapshot()
    assert snap is not None and 1.4 < snap.end_s - snap.start_s < 2.0
    out = seg.push(b"\x00\x00" * 16000)  # 1 s silence closes the utterance
    assert len(out) == 1 and seg.snapshot() is None
    # Trailing silence is trimmed to a short tail, and the speech end is known.
    assert out[0].speech_end_offset_s <= (out[0].end_s - out[0].start_s)
