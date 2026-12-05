"""Storyboard card for a B-roll reel: one numbered tile per cutaway (the clip's frame + the line it covers).

  python3 -I storyboard.py <shots.json> <out.jpg> [--title "Reel 1 · B-roll"]

shots.json (the brain writes it while planning B-roll, one entry per cutaway, in order):
  [{"n": 1, "at": 3.2, "dur": 2.5, "line": "you had to depend on a person",
    "feeling": "frustrated", "idea": "dependence", "file": "/abs/clip.mp4", "in": 12.0,
    "clip_id": "<drive id or null>", "why": "phone buzzing, him waiting on a reply"}]
Entries with "file": null are planned non-B-roll beats (stay on Nihar / text animation / proof): drawn as a text tile.

de.py draft --storyboard <out.jpg> --shots <shots.json> sends it right under the reel preview, so Nihar can say
"swap 3: something calmer" through the normal ✏️ Edit button.
"""
import base64, html, json, os, subprocess, sys, tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

COLS, TILE_W, THUMB_H = 4, 250, 330


def _thumb(path, t, out):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{max(0.0, float(t)):.2f}", "-i", path, "-frames:v", "1",
                    "-vf", f"scale={TILE_W * 2}:{THUMB_H * 2}:force_original_aspect_ratio=increase,crop={TILE_W * 2}:{THUMB_H * 2}",
                    "-q:v", "4", out], check=True, capture_output=True)
    return "data:image/jpeg;base64," + base64.b64encode(open(out, "rb").read()).decode()


def build(shots_file, out, title=""):
    shots = json.load(open(shots_file))
    tmp = tempfile.mkdtemp(prefix="sb-")
    tiles = []
    for i, s in enumerate(shots):
        n = s.get("n", i + 1)
        line = html.escape((s.get("line") or "")[:90])
        meta = html.escape(" · ".join(x for x in (s.get("feeling"), s.get("idea")) if x))
        at = f"{float(s.get('at', 0)):.1f}s"
        if s.get("file"):
            try:
                img = f'<img src="{_thumb(s["file"], s.get("in", 0), os.path.join(tmp, f"{n}.jpg"))}">'
            except Exception:  # noqa: BLE001
                img = '<div class="ph">clip unreadable</div>'
        else:
            img = f'<div class="ph">{html.escape(s.get("why") or "stays on you")}</div>'
        tiles.append(f'<div class="t"><div class="n">{n}</div>{img}<div class="at">{at}</div>'
                     f'<div class="l">“{line}”</div><div class="m">{meta}</div></div>')
    rows = (len(tiles) + COLS - 1) // COLS
    h = 90 + rows * (THUMB_H + 120)
    w = COLS * (TILE_W + 16) + 24
    page = f"""<!doctype html><meta charset="utf-8"><style>
      body{{margin:0;background:#111;font-family:-apple-system,Helvetica,Arial,sans-serif;color:#eee}}
      h1{{font-size:24px;margin:18px 16px 8px}} .g{{display:flex;flex-wrap:wrap;gap:16px;padding:8px 12px}}
      .t{{width:{TILE_W}px;position:relative}} .t img,.ph{{width:{TILE_W}px;height:{THUMB_H}px;object-fit:cover;border-radius:10px;display:block}}
      .ph{{background:#2a2a2a;display:flex;align-items:center;justify-content:center;text-align:center;padding:12px;box-sizing:border-box;color:#aaa;font-size:16px}}
      .n{{position:absolute;top:8px;left:8px;background:#C23913;color:#fff;font-weight:800;font-size:26px;border-radius:8px;padding:2px 12px}}
      .at{{position:absolute;top:10px;right:8px;background:rgba(0,0,0,.65);font-size:15px;border-radius:6px;padding:2px 8px}}
      .l{{font-size:16px;line-height:1.3;margin-top:8px}} .m{{font-size:13px;color:#999;margin-top:4px}}
    </style><h1>{html.escape(title or "Storyboard")} · {len(shots)} scenes</h1><div class="g">{''.join(tiles)}</div>"""
    page_path = os.path.join(tmp, "sb.html")
    open(page_path, "w").write(page)
    import browser  # noqa: E402  (headless shell, never the Chrome app)
    png = os.path.join(tmp, "sb.png")
    browser.screenshot(page_path, png, w, h)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", png, "-q:v", "3", out], check=True)
    print(out)
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    build(a[0], a[1], a[a.index("--title") + 1] if "--title" in a else "")
