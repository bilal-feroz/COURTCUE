"""Scene timing + word-timed captions for the COURTCUE brag film.

The voice is the clock: each scene has a length and an offset where its
narration clip starts. Word times come from transcribing the generated clips;
caption text comes from the written script (so brand names are spelled right).

    python tools/build_timing.py   (from brag-output/)
"""

from __future__ import annotations

import difflib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMP = ROOT / "composition"

# id, narration clip, narration offset inside the scene (s), slot (s) or None,
# and for None the hold after the narration ends (negative = an L-cut: the next
# scene arrives under the last word). Cuts follow the voice, so nothing sits
# silent between scenes.
SCENES = [
    ("hook", "h01", 4.85, 7.3, 0),
    ("open", "s01", 1.2, None, 0.4),
    ("oldway", "s02", 1.2, None, 0.7),
    ("title", "s03", 3.0, None, 0.5),
    ("glasses", "s04", 1.0, 13.5, 0),
    ("moment", "m01", 4.4, None, 0.25),
    ("cue", "s05", 1.0, None, 0.0),
    ("inside", "i01", 1.0, 14.6, 0),
    ("flow", "s06", 1.0, None, 0.0),
    ("unknown", "s07", 1.0, None, 0.6),
    ("control", "s08", 1.0, None, 0.25),
    ("trust", "s09", 1.0, None, 0.3),
    ("review", "s10", 1.0, 9.3, 0),
    ("proof", "s11", 1.0, 11.2, 0),
    ("close", "s12", 1.2, 13.8, 0),
]

# Lines already written large on screen get no subtitle underneath.
NO_CAPTIONS = {"h01"}

# What the subtitles say (written forms; the TTS input spelled some words out).
DISPLAY = {
    "s01": "Abu Dhabi. A hospital consultation. A doctor speaks, a patient listens… and in between, an interpreter carries every single word. Then a word arrives that they've never heard. Cholecystectomy. And they have about a second to get it right.",
    "s02": "Look down at a phone, and the next sentence is already gone. In a clinic, or a courtroom, one missed word can change what someone agrees to.",
    "s03": "So we built COURTCUE. Terminology cues for interpreters, on Even Realities G2.",
    "s04": "The glasses listen through their own microphones, only after the interpreter taps start. COURTCUE finds the specialist terms, and places one quiet card in their line of sight.",
    "s05": "The term. Its Arabic equivalent, drawn right on the lens. And five words that explain it. Often there, before the doctor has even finished the sentence.",
    "s06": "One card at a time. Abbreviations, expanded. Repeats stay quiet. And when a word has two meanings, like discharge, COURTCUE reads the sentence around it, and picks the right one.",
    "s07": "When a term isn't in the glossary, Claude explains it in a few words, clearly marked unverified. And if even Claude isn't sure, the card simply says so. COURTCUE never invents a definition.",
    "s08": "Everything happens on the glasses. Tap for details. Swipe for history. Use the ring, or just say: “COURTCUE, save this term.” A long press pauses, and the microphone really turns off.",
    "s09": "No audio is stored. No transcript is stored. The listening light only shines when sound is really arriving, and every card shows where it came from.",
    "s10": "After the session, unknown terms become verified glossary entries. Next time, they're simply known.",
    "s11": "28 of 29 terms caught, through real speech recognition. 81 automated tests. Verified in the official Even Hub simulator.",
    "h01": "Remember this sentence. It's coming back.",
    "m01": "Same sentence. This time, the answer is already there.",
    "i01": "Inside that second: the glasses stream their own audio. Speech recognition guesses fast, then checks carefully. The engine matches the glossary, even half-heard words. Only unknown terms reach Claude.",
    "s12": "COURTCUE doesn't replace interpreters. It gives them the right word, at the exact moment they need it… without ever looking away.",
}


def norm(w: str) -> str:
    w = w.lower().replace("’", "'")
    w = {"courtcue": "court", "28": "twenty", "29": "twenty", "81": "eighty", "g2": "g"}.get(re.sub(r"[^a-z0-9']", "", w), w)
    return re.sub(r"[^a-z0-9']", "", w)


def duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout
    return float(out.strip())


def align(display: list[str], heard: list[dict]) -> list[tuple[float, float]]:
    """Give every display word a (start, end) from the transcript."""
    a = [norm(w) for w in display]
    b = [norm(w["w"]) for w in heard]
    times: list[tuple[float, float] | None] = [None] * len(display)
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                times[i1 + k] = (heard[j1 + k]["s"], heard[j1 + k]["e"])
        elif tag == "replace" and j2 > j1:
            # Spread the heard span over the display words by character count.
            s, e = heard[j1]["s"], heard[j2 - 1]["e"]
            lens = [max(1, len(w)) for w in display[i1:i2]]
            tot, acc = sum(lens), 0
            for k, n in enumerate(lens):
                times[i1 + k] = (s + (e - s) * acc / tot, s + (e - s) * (acc + n) / tot)
                acc += n
    # Interpolate anything left (inserted words) from neighbours.
    for i, t in enumerate(times):
        if t is None:
            prev = next((times[j] for j in range(i - 1, -1, -1) if times[j]), (0.0, 0.0))
            nxt = next((times[j] for j in range(i + 1, len(times)) if times[j]), (prev[1] + 0.3, prev[1] + 0.3))
            times[i] = (prev[1], max(prev[1] + 0.05, nxt[0]))
    return times  # type: ignore[return-value]


def groups(words: list[str], times: list[tuple[float, float]]) -> list[dict]:
    out, cur = [], []
    for i, w in enumerate(words):
        cur.append(i)
        end_sentence = bool(re.search(r"[.!?…:”]$", w))
        pause = i + 1 < len(words) and times[i + 1][0] - times[i][1] >= 0.15
        comma = w.endswith(",")
        # Never leave a sentence's last word or two alone on a line of their own.
        ends_soon = any(re.search(r"[.!?…:”]$", words[j]) for j in range(i + 1, min(i + 3, len(words))))
        full = len(cur) >= 6 and not (ends_soon and len(cur) < 8)
        if end_sentence or full or (comma and len(cur) >= 3) or (pause and len(cur) >= 3):
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return [
        {"text": " ".join(words[i] for i in g), "start": times[g[0]][0], "end": times[g[-1]][1]}
        for g in out
    ]


def main() -> None:
    heard = json.loads((ROOT / "vo" / "words.json").read_text(encoding="utf-8"))
    t = 0.0
    timeline, captions, anchors = [], [], {}
    for sid, clip, offset, slot, hold in SCENES:
        wav = COMP / "assets" / "vo" / f"{clip}.wav"
        dur = duration(wav)
        if slot is None:
            slot = round(offset + dur + hold, 2)
        words = DISPLAY[clip].split()
        times = align(words, heard[clip])
        anchors[sid] = [(w, round(offset + s, 2)) for w, (s, _) in zip(words, times)]
        for g in ([] if clip in NO_CAPTIONS else groups(words, times)):
            captions.append({
                "text": g["text"],
                "start": round(t + offset + g["start"] - 0.05, 3),
                "end": round(t + offset + g["end"] + 0.12, 3),
            })
        timeline.append({"id": sid, "start": round(t, 3), "duration": slot, "vo": clip,
                         "vo_start": round(t + offset, 3), "vo_duration": round(dur, 3)})
        t += slot
    # Captions never overlap: each closes before the next opens.
    for a, b in zip(captions, captions[1:]):
        a["end"] = min(a["end"], round(b["start"] - 0.02, 3))
    (ROOT / "vo" / "timeline.json").write_text(json.dumps(
        {"total": round(t, 3), "scenes": timeline, "captions": captions, "anchors": anchors},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"total {t:.1f}s, {len(captions)} caption groups")
    for s in timeline:
        print(f"{s['id']:8} start {s['start']:6.1f}  vo {s['vo_start']:6.1f}+{s['vo_duration']:.1f}")


if __name__ == "__main__":
    main()
