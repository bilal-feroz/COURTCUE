"""Stream a 16 kHz mono WAV through the real STT provider and terminology engine.

Prints each recognised utterance, what the lens would show, and the delay
between the end of the phrase and the cue. Used to produce the results table
in the README.

    python scripts/stt_check.py data/demo_audio/medical.wav --domain medical
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from courtcue.engine import TerminologyEngine, Utterance, parse_command  # noqa: E402
from courtcue.samples import entries_from_sample  # noqa: E402
from courtcue.stt import make_provider  # noqa: E402
from courtcue.stt.base import RecognisedSegment  # noqa: E402


def hotwords_for(entries) -> list[str]:
    words = []
    for e in entries:
        words.append(e.term)
        if e.abbreviation:
            words.append(e.abbreviation)
    return words


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("wav")
    ap.add_argument("--domain", default="medical")
    ap.add_argument("--realtime", action="store_true", help="feed audio at real speed")
    args = ap.parse_args()

    entries = entries_from_sample(args.domain)
    engine = TerminologyEngine(entries, args.domain)
    provider = make_provider()
    if not provider.available:
        print("STT unavailable:", provider.unavailable_reason)
        return 1
    if hasattr(provider, "warm_up"):
        t0 = time.perf_counter()
        await provider.warm_up()
        print(f"model ready in {time.perf_counter() - t0:.1f}s")

    stream_started = time.perf_counter()
    audio_clock = {"t": 0.0}
    rows = []

    async def on_segment(seg: RecognisedSegment) -> None:
        wall = time.perf_counter() - stream_started
        # In --realtime mode the audio clock is paced to the wall clock, so
        # "audio t" is when the cue would appear relative to the recording.
        lag = audio_clock["t"] - seg.end_s if args.realtime else float("nan")
        if not seg.is_final:
            early = engine.process(Utterance(seg.text, seg.start_s, seg.end_s, seg.confidence), interim=True)
            if early.hits:
                print(f"{'':16}early lens → {', '.join(h.entry.term for h in early.hits)}"
                      + (f"   (audio t={audio_clock['t']:.1f}s, sentence still in progress)" if args.realtime else ""))
            return
        cmd = parse_command(seg.text, seg.speaker_role)
        res = engine.process(Utterance(seg.text, seg.start_s, seg.end_s, seg.confidence, speaker_role=seg.speaker_role))
        cues = [f"{h.entry.term}{' ?' if h.uncertain else ''}" for h in res.hits]
        cues += [f"[unknown] {u.surface}" for u in res.unknowns]
        quiet = [h.entry.term for h in res.suppressed]
        rows.append((seg, cues, cmd, lag))
        conf = f"{seg.confidence:.2f}" if seg.confidence is not None else " -- "
        print(f"{seg.start_s:6.1f}-{seg.end_s:5.1f}s conf {conf}  \"{seg.text}\"")
        if cmd:
            print(f"{'':16}command → {cmd.intent.value}")
        if cues:
            print(f"{'':16}lens → {', '.join(cues)}" + (f"   (audio t={audio_clock['t']:.1f}s, {lag:.1f}s after the sentence ended)" if args.realtime else ""))
        if quiet:
            print(f"{'':16}suppressed repeat → {', '.join(quiet)}")

    async def on_error(msg: str) -> None:
        print("STT error:", msg)

    stream = await provider.open(on_segment, on_error, hotwords_for(entries), "en")
    with wave.open(args.wav, "rb") as w:
        assert w.getframerate() == 16000 and w.getnchannels() == 1 and w.getsampwidth() == 2, "need 16 kHz mono s16"
        frame = 1600  # 100 ms, like the glasses
        while True:
            data = w.readframes(frame)
            if not data:
                break
            await stream.feed(data, "unknown")
            audio_clock["t"] += frame / 16000
            if args.realtime:
                # Pace against the start time, not per frame, so there is no drift.
                ahead = stream_started + audio_clock["t"] - time.perf_counter()
                await asyncio.sleep(max(0.0, ahead))
    await stream.close()
    total = time.perf_counter() - stream_started
    print(f"\n{len(rows)} utterances, processed {audio_clock['t']:.0f}s of audio in {total:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
