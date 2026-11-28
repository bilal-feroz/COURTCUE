"""Write composition/index.html (scene hosts, narration, SFX) and the captions scene
from vo/timeline.json, so the voice stays the clock if the script changes.

    python tools/build_root.py   (from brag-output/)
"""

from __future__ import annotations

import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMP = ROOT / "composition"
T = json.loads((ROOT / "vo" / "timeline.json").read_text(encoding="utf-8"))
START = {s["id"]: s["start"] for s in T["scenes"]}

# (scene, seconds into scene, file, volume) — each sound has a visible cause.
SFX = [
    ("open", 15.85, "impactSoft_medium_002.ogg", 0.5),       # the word stalls
    ("oldway", 1.55, "keypress-004.wav", 0.22),              # typing "chole…"
    ("oldway", 1.72, "keypress-011.wav", 0.22),
    ("oldway", 1.90, "keypress-019.wav", 0.22),
    ("oldway", 4.25, "bong_001.ogg", 0.35),                  # "2 sentences missed"
    ("title", 3.50, "impactBell_heavy_000.ogg", 0.5),        # COURTCUE mark
    ("glasses", 2.72, "bong_001.ogg", 0.3),                  # mic callout
    ("glasses", 9.70, "bong_001.ogg", 0.3),                  # card in the lens
    ("cue", 0.35, "impactSoft_medium_001.ogg", 0.45),        # card lands
    ("flow", 2.84, "impactSoft_medium_004.ogg", 0.35),       # HbA1c card
    ("flow", 8.45, "impactSoft_medium_002.ogg", 0.35),       # discharge split
    ("unknown", 3.10, "bong_001.ogg", 0.38),                 # Claude card
    ("unknown", 11.10, "impactSoft_medium_001.ogg", 0.45),   # never invents
    ("control", 3.50, "click2.ogg", 0.5),                    # tap
    ("control", 4.96, "click2.ogg", 0.45),                # swipe
    ("control", 6.30, "click2.ogg", 0.45),                   # ring
    ("control", 9.40, "bong_001.ogg", 0.4),                  # saved
    ("control", 10.60, "switch_007.ogg", 0.42),              # pause
    ("review", 3.40, "click2.ogg", 0.45),                 # add to glossary
    ("review", 5.74, "bong_001.ogg", 0.32),                  # MY TERMS
    ("proof", 1.00, "impactSoft_medium_004.ogg", 0.38),      # 28/29 lands
    ("close", 9.60, "impactBell_heavy_003.ogg", 0.48),       # final mark
]


def sfx_len(name: str) -> float:
    """Real length of a sound file, so each audio slot matches its media."""
    import subprocess
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                          str(COMP / "assets" / "sfx" / name)], capture_output=True, text=True, check=True).stdout
    return round(float(out.strip()), 3)


def root_html() -> str:
    hosts = []
    for i, s in enumerate(T["scenes"]):
        hosts.append(
            f'      <div id="{s["id"]}" data-composition-id="{s["id"]}" data-composition-src="compositions/{s["id"]}.html" '
            f'data-start="{s["start"]}" data-duration="{s["duration"]}" data-track-index="1" data-track-kind="graphics" '
            f'data-width="1920" data-height="1080" style="z-index:1"></div>'
        )
    vo = [
        f'      <audio id="vo-{s["vo"]}" class="clip" data-start="{s["vo_start"]}" data-duration="{s["vo_duration"]}" '
        f'data-track-index="20" data-volume="1" src="assets/vo/{s["vo"]}.wav"></audio>'
        for s in T["scenes"]
    ]
    sfx = []
    for n, (scene, t, f, v) in enumerate(SFX):
        sfx.append(
            f'      <audio id="sfx-{n:02d}" class="clip" data-start="{round(START[scene] + t, 3)}" data-duration="{sfx_len(f)}" '
            f'data-track-index="{21 + n % 3}" data-volume="{v}" src="assets/sfx/{f}"></audio>'
        )
    total = T["total"]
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
    <div id="root" data-composition-id="main" data-start="0" data-duration="{total}" data-width="1920" data-height="1080">
{chr(10).join(hosts)}
      <div id="captions" data-composition-id="captions" data-composition-src="compositions/captions.html" data-start="0" data-duration="{total}" data-track-index="2" data-track-kind="captions" data-width="1920" data-height="1080" style="z-index:50"></div>
      <div id="vignette" class="clip" data-start="0" data-duration="{total}" data-track-index="3" data-layout-ignore></div>
{chr(10).join(vo)}
{chr(10).join(sfx)}
    </div>
    <script>
      const tl = gsap.timeline({{ paused: true }});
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
    print(f"index.html: {len(T['scenes'])} scenes, {len(SFX)} sfx; captions: {len(T['captions'])} groups")


if __name__ == "__main__":
    main()
