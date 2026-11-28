"""Write composition/index.html (scene hosts, voices, beds, SFX, seams) and the
captions scene from vo/timeline.json, so the voice stays the clock if the script
changes.

    python tools/build_root.py   (from brag-output/)
"""

from __future__ import annotations

import html
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMP = ROOT / "composition"
T = json.loads((ROOT / "vo" / "timeline.json").read_text(encoding="utf-8"))
START = {s["id"]: s["start"] for s in T["scenes"]}


def ticks(scene: str, t0: float, n: int, vol: float) -> list[tuple[str, float, str, float]]:
    return [(scene, round(t0 + k * 0.1, 2), "design/tick.wav", vol) for k in range(n)]


# (scene, seconds into scene, file, volume) — each sound has a visible cause.
# Files under design/ are synthesised by tools/make_sound_design.py.
SFX = [
    # Hook: a heartbeat, the sentence, the slam, one second ticking away, the rewind.
    ("hook", 0.03, "design/heart.wav", 0.9),
    ("hook", 1.09, "design/heart.wav", 0.7),
    ("hook", 1.8, "design/swell.wav", 0.8),
    ("hook", 3.19, "design/impact.wav", 0.9),
    ("hook", 3.4, "design/heart.wav", 0.8),
    ("hook", 3.96, "design/heart.wav", 0.8),
    ("hook", 4.44, "design/heart.wav", 0.8),
    *ticks("hook", 3.5, 10, 0.6),
    ("hook", 4.4, "design/whoosh.wav", 0.55),
    ("hook", 4.72, "design/glitch.wav", 0.6),
    ("hook", 6.85, "design/rewind.wav", 0.7),
    ("hook", 7.1, "design/heart.wav", 0.8),
    # The problem.
    ("open", 0.1, "design/heart.wav", 0.6),
    ("open", 13.85, "impactSoft_medium_002.ogg", 0.5),       # the word stalls
    *ticks("open", 15.6, 10, 0.4),                           # the same second, again
    ("oldway", 1.55, "keypress-004.wav", 0.22),              # typing "chole…"
    ("oldway", 1.72, "keypress-011.wav", 0.22),
    ("oldway", 1.90, "keypress-019.wav", 0.22),
    ("oldway", 4.25, "bong_001.ogg", 0.35),                  # "2 sentences missed"
    # The turn.
    ("title", 0.35, "design/heart.wav", 0.7),                # a slow heartbeat under the question
    ("title", 1.45, "design/heart.wav", 0.6),
    ("title", 1.95, "design/swell.wav", 0.75),
    ("title", 3.45, "design/impact.wav", 0.85),
    ("title", 3.50, "impactBell_heavy_000.ogg", 0.45),       # COURTCUE mark
    ("glasses", 2.72, "bong_001.ogg", 0.3),                  # mic callout
    ("glasses", 9.70, "bong_001.ogg", 0.3),                  # card in the lens
    ("glasses", 12.2, "design/whoosh_r.wav", 0.6),           # push into the lens
    # The payoff: the same sentence.
    ("moment", 0.0, "design/rewind.wav", 0.6),
    ("moment", 1.95, "design/swell.wav", 0.7),
    ("moment", 3.3, "design/snap.wav", 0.9),
    ("moment", 3.32, "design/blip.wav", 0.8),
    ("moment", 3.3, "design/impact.wav", 0.5),
    ("cue", 1.05, "design/tick.wav", 0.5),                   # callouts
    ("cue", 2.1, "design/tick.wav", 0.5),
    ("cue", 5.25, "design/tick.wav", 0.5),
    ("cue", 6.5, "design/tick.wav", 0.5),
    # Inside that second.
    ("inside", 0.1, "design/whoosh.wav", 0.4),
    ("inside", 2.5, "design/blip.wav", 0.45),
    ("inside", 4.75, "design/tick.wav", 0.5),
    ("inside", 5.08, "design/blip.wav", 0.45),
    ("inside", 8.4, "design/tick.wav", 0.5),
    ("inside", 8.74, "design/blip.wav", 0.45),
    ("inside", 12.5, "design/tick.wav", 0.5),
    ("inside", 12.82, "design/blip.wav", 0.45),
    ("inside", 13.8, "design/tick.wav", 0.5),
    ("inside", 14.14, "design/snap.wav", 0.85),
    ("inside", 14.16, "design/blip.wav", 0.7),
    # Features.
    ("flow", 0.95, "design/blip.wav", 0.45),
    ("flow", 2.84, "impactSoft_medium_004.ogg", 0.35),       # HbA1c card
    ("flow", 8.45, "impactSoft_medium_002.ogg", 0.35),       # discharge split
    ("unknown", 3.10, "bong_001.ogg", 0.38),                 # Claude card
    ("unknown", 9.2, "design/riser.wav", 0.6),
    ("unknown", 11.10, "design/impact.wav", 0.7),            # never invents
    ("unknown", 11.10, "impactSoft_medium_001.ogg", 0.4),
    ("control", 3.50, "click2.ogg", 0.5),                    # tap
    ("control", 4.96, "click2.ogg", 0.45),                   # swipe
    ("control", 6.30, "click2.ogg", 0.45),                   # ring
    ("control", 9.40, "bong_001.ogg", 0.4),                  # saved
    ("control", 10.60, "switch_007.ogg", 0.42),              # pause
    ("trust", 0.95, "design/impact.wav", 0.45),              # NO AUDIO STORED
    ("trust", 2.85, "design/impact.wav", 0.35),              # NO TRANSCRIPT STORED
    ("trust", 9.0, "design/blip.wav", 0.4),
    ("review", 3.40, "click2.ogg", 0.45),                    # add to glossary
    ("review", 5.74, "bong_001.ogg", 0.32),                  # MY TERMS
    ("proof", 1.00, "impactSoft_medium_004.ogg", 0.38),      # 28/29 lands
    *ticks("proof", 0.95, 13, 0.3),                          # count-ups
    *ticks("proof", 5.75, 13, 0.3),
    ("proof", 8.05, "design/impact.wav", 0.45),
    # The close, and the loop back to the first frame.
    ("close", 8.15, "design/swell.wav", 0.7),
    ("close", 9.55, "design/impact.wav", 0.8),
    ("close", 9.60, "impactBell_heavy_003.ogg", 0.48),       # final mark
    ("close", 12.55, "design/whoosh.wav", 0.4),
    ("close", 13.0, "design/heart.wav", 0.8),
]

# How each scene hands over to the next. A whip smears the outgoing scene off to
# the left and the next one in from the right (render-time motion blur draws the
# smear); "up" whips vertically. Other seams are cut inside the scenes: a match
# on the heartbeat line, a push into the lens, a carry-across.
SEAMS = {
    ("open", "oldway"): "whip", ("title", "glasses"): "whip", ("inside", "flow"): "whip",
    ("flow", "unknown"): "whip", ("unknown", "control"): "whip", ("trust", "review"): "whip",
    ("review", "proof"): "up", ("proof", "close"): "whip",
}

# Voices that are not the narrator: the doctor, in the room.
# (scene, seconds into scene, file, volume lane as (clip seconds, gain) or None)
DOCTOR = [
    ("hook", 0.55, "d01h.wav", None),
    ("moment", 0.3, "d01.wav", [(0, 1), (3.85, 1), (4.1, 0.28)]),
]


def sfx_len(name: str, folder: str = "sfx") -> float:
    """Real length of a sound file, so each audio slot matches its media."""
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                          str(COMP / "assets" / folder / name)], capture_output=True, text=True, check=True).stdout
    return round(float(out.strip()), 3)


def root_html() -> str:
    scenes = T["scenes"]
    total = T["total"]
    hosts = [
        f'      <div id="{s["id"]}" data-composition-id="{s["id"]}" data-composition-src="compositions/{s["id"]}.html" '
        f'data-start="{s["start"]}" data-duration="{s["duration"]}" data-track-index="1" data-track-kind="graphics" '
        f'data-width="1920" data-height="1080" style="z-index:1"></div>'
        for s in scenes
    ]
    audio = [
        f'      <audio id="vo-{s["vo"]}" class="clip" data-start="{s["vo_start"]}" data-duration="{s["vo_duration"]}" '
        f'data-track-index="20" data-volume="1" src="assets/vo/{s["vo"]}.wav"></audio>'
        for s in scenes
    ]
    for n, (scene, t, f, lane) in enumerate(DOCTOR):
        auto = ""
        if lane:
            pts = ",".join('{"t":%s,"v":%s}' % (a, b) for a, b in lane)
            auto = " data-automation='{\"version\":1,\"lanes\":[{\"target\":\"volume\",\"points\":[%s]}]}'" % pts
        audio.append(
            f'      <audio id="doc-{n}" class="clip" data-start="{round(START[scene] + t, 3)}" data-duration="{sfx_len(f, "vo")}" '
            f'data-track-index="19" data-volume="1"{auto} src="assets/vo/{f}"></audio>'
        )
    # Beds: the hospital room until the turn, then clean air to the end. Never silent.
    turn = START["title"]
    audio.append(
        f'      <audio id="bed-room" class="clip" data-start="0" data-duration="{round(turn + 1.2, 3)}" data-track-index="18" '
        f'data-volume="1.6" data-fade-in="0.4" data-fade-out="1.2" src="assets/sfx/design/room.wav"></audio>'
    )
    audio.append(
        f'      <audio id="bed-air" class="clip" data-start="{turn}" data-duration="{round(total - turn, 3)}" data-track-index="17" '
        f'data-volume="1.5" data-fade-in="0.8" data-fade-out="1.2" src="assets/sfx/design/air.wav"></audio>'
    )
    seam_js, seam_sfx = [], []
    for a, b in zip(scenes, scenes[1:]):
        kind = SEAMS.get((a["id"], b["id"]))
        if not kind:
            continue
        cut = b["start"]
        axis, out, inn = ("x", -340, 380) if kind == "whip" else ("y", -300, 340)
        seam_js.append(
            f'      tl.to("#{a["id"]}", {{ {axis}: {out}, duration: 0.2, ease: "power3.in" }}, {round(cut - 0.2, 3)});\n'
            f'      tl.fromTo("#{b["id"]}", {{ {axis}: {inn} }}, {{ {axis}: 0, duration: 0.5, ease: "expo.out" }}, {cut});'
        )
        seam_sfx.append((round(cut - 0.3, 3), "design/whoosh.wav", 0.5))
    sfx = sorted([(round(START[sc] + t, 3), f, v) for sc, t, f, v in SFX] + seam_sfx)
    lane_end: list[float] = []  # Studio lanes: a sound goes on the first lane that is free.
    for n, (t, f, v) in enumerate(sfx):
        length = sfx_len(f)
        lane = next((i for i, end in enumerate(lane_end) if end <= t), None)
        if lane is None:
            lane_end.append(0.0)
            lane = len(lane_end) - 1
        lane_end[lane] = t + length
        audio.append(
            f'      <audio id="sfx-{n:03d}" class="clip" data-start="{t}" data-duration="{length}" '
            f'data-track-index="{21 + lane}" data-volume="{v}" src="assets/sfx/{f}"></audio>'
        )
    return f"""<!doctype html>
<html lang="en" data-composition-variables='[
  {{"id":"color-ground","type":"color","label":"Background","default":"#07090A"}},
  {{"id":"color-ink","type":"color","label":"Text","default":"#E8EBE7"}},
  {{"id":"color-accent","type":"color","label":"G2 green","default":"#3CFA44"}},
  {{"id":"color-alert","type":"color","label":"Problem amber","default":"#F2C14E"}},
  {{"id":"font-display","type":"string","label":"Display font","default":"Oswald"}}
]'>
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1920, height=1080" />
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
    <style>
      @font-face {{ font-family: "Noto Sans Arabic"; src: url("assets/fonts/NotoSansArabic-Bold.woff2") format("woff2"); font-weight: 700; }}
      :root {{ --color-ground: #07090A; --color-ink: #E8EBE7; --color-accent: #3CFA44; --color-alert: #F2C14E; --font-display: "Oswald"; }}
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{ width: 1920px; height: 1080px; overflow: hidden; background: var(--color-ground); }}
      #root {{ width: 100%; height: 100%; position: relative; background: var(--color-ground); }}
      #vignette {{ position: absolute; inset: 0; z-index: 40; pointer-events: none;
        background: radial-gradient(ellipse 75% 70% at 50% 46%, rgba(0,0,0,0) 55%, rgba(0,0,0,0.55) 100%); }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{total}" data-width="1920" data-height="1080" data-motion-blur="on">
{chr(10).join(hosts)}
      <div id="captions" data-composition-id="captions" data-composition-src="compositions/captions.html" data-start="0" data-duration="{total}" data-track-index="2" data-track-kind="captions" data-width="1920" data-height="1080" style="z-index:50" data-motion-blur="off"></div>
      <div id="vignette" class="clip" data-start="0" data-duration="{total}" data-track-index="3" data-layout-ignore data-motion-blur="off"></div>
{chr(10).join(audio)}
    </div>
    <script>
      const tl = gsap.timeline({{ paused: true }});
{chr(10).join(seam_js)}
      window.__timelines["main"] = tl;
    </script>
  </body>
</html>
"""


def captions_html() -> str:
    groups, tweens = [], []
    for i, c in enumerate(T["captions"]):
        text = html.escape(c["text"])
        groups.append(f'    <div id="cap-{i}" class="cap"><span>{text}</span></div>')
        s, e = c["start"], c["end"]
        tweens.append(
            f'    tl.fromTo("#cap-{i}", {{opacity: 0}}, {{opacity: 1, duration: 0.14, ease: "power2.out"}}, {s});\n'
            f'    tl.to("#cap-{i}", {{opacity: 0, duration: 0.12, ease: "power2.in"}}, {round(e - 0.12, 3)});\n'
            f'    tl.set("#cap-{i}", {{visibility: "hidden"}}, {e});'
        )
    return f"""<template>
  <style>
    #root {{ position: absolute; inset: 0; pointer-events: none; }}
    .cap {{ position: absolute; left: 0; right: 0; bottom: 112px; text-align: center; opacity: 0; }}
    .cap span {{ display: inline-block; font-family: "Inter", sans-serif; font-weight: 400; font-size: 30px; line-height: 1.3;
      color: #E8EBE7; letter-spacing: 0.005em; padding: 7px 18px 8px; border-radius: 10px;
      background: rgba(7, 9, 10, 0.62); }}
  </style>
  <div id="root" data-composition-id="captions" data-width="1920" data-height="1080" data-layout-allow-caption-zone>
{chr(10).join(groups)}
  </div>
  <script>
    const tl = gsap.timeline({{ paused: true }});
{chr(10).join(tweens)}
    window.__timelines["captions"] = tl;
  </script>
</template>
"""


def main() -> None:
    (COMP / "compositions").mkdir(exist_ok=True)
    (COMP / "index.html").write_text(root_html(), encoding="utf-8")
    (COMP / "compositions" / "captions.html").write_text(captions_html(), encoding="utf-8")
    print(f"index.html: {len(T['scenes'])} scenes, {len(SFX)} sfx + seams; captions: {len(T['captions'])} groups")


if __name__ == "__main__":
    main()
