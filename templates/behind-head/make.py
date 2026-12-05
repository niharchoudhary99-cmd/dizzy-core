#!/usr/bin/env python3
"""Behind-the-head look (house look #2, 2026-12-01; ref @vault_visuals_media in Content Engine/Reel Motion Style.md).

  python3 templates/behind-head/make.py beats.json face.json <out_dir>

Writes three HyperFrames projects with the SAME timeline, rendered with `npx hyperframes render --format mov` (alpha):
  <out_dir>/back   type + glass cards that sit BEHIND him (composited under the person matte)
  <out_dir>/glass  white card shapes only: the mask where the wall behind a card is frosted (blurred) in ffmpeg
  <out_dir>/front  the few lines that sit IN FRONT of him (chest-height ending)
Then tools/look/composite.py stacks: graded cut -> frosted glass -> back -> him (matte) -> front.

beats.json:
 {"duration": 88.7,
  "beats": [{"id": "b1", "t": 0, "end": 1.4, "pos": "head|top|chest", "color": "orange|ink|cream|navy|gold",
             "front": false, "stair": false,
             "lines": [[["In", "soft", 0.09], ["1963", "num", 0.24]], ...]}],      # token = [text, soft|key|num, time]
  "cards": [{"id": "c1", "kind": "grid100|hurdles|ticket|meter|pills|chart", "t": 10.3, "end": 13.3,
             "x": 520, "y": 660, "rot": -5, ...kind options...}]}
Positions use his head from face.json (tools/look/matte.py): "head" puts the LAST line across the top of his head
(the bottom of the letters tucks behind his hair), earlier lines stack above it; "top" stacks down from y=230;
"chest" stacks down from y=1290 and belongs in the front layer.
"""
import json, os, shutil, sys, html

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, "fonts")   # AW Serif/Sans (Fraunces, Work Sans) + Instrument Serif Italic (OFL), in the repo so cloud runs have them
W, H, MAXW = 1080, 1920, 940
COL = {"orange": "#EA4C1F", "ink": "#191611", "cream": "#FFF3DF", "navy": "#1B2D47", "gold": "#F6BE4F"}  # ink/navy vanish on dark ceilings: prefer orange/cream/gold
SHADOW = {"orange": "0 6px 26px rgba(70,22,0,.28)", "ink": "0 0 26px rgba(255,236,206,.55)",
          "navy": "0 0 26px rgba(255,236,206,.5)", "cream": "0 6px 30px rgba(20,10,0,.45)", "gold": "0 6px 28px rgba(40,18,0,.42)"}
ADV = {"key": 0.66, "num": 0.60, "soft": 0.40}          # average advance per character (em), for fitting
BASE = {"key": 178, "num": 230, "soft": 84}


def esc(s): return html.escape(s, quote=True)


def fit(line):
    """font sizes for one line so it fits MAXW; soft words stay ~0.47x the key size"""
    sizes = [BASE[k] for _, k, _ in line]
    width = sum(len(t) * ADV[k] * s for (t, k, _), s in zip(line, sizes)) + 26 * (len(line) - 1)
    f = min(1.0, MAXW / width) if width else 1
    return [int(s * f) for s in sizes]


def head_at(face, t0, t1):
    F, fps = face["faces"], face["fps"]
    rows = F[int(t0 * fps):max(int(t0 * fps) + 1, int(t1 * fps))] or F[-1:]
    n = len(rows)
    return [sum(r[i] for r in rows) / n for i in range(4)]   # cx, cy, face_w, head_top


def build(spec, face, mode):
    dur = spec["duration"]
    out, js = [], []
    wid = 0
    for b in spec["beats"]:
        front = b.get("front", False)
        col = b.get("color", "orange")
        cx, cy, fw, top = head_at(face, b["t"], b["end"])
        lines = b["lines"]
        sized = [fit(l) for l in lines]
        heights = [max(s) * 1.02 for s in sized]
        if b["pos"] == "head":
            y_last = top - 0.52 * heights[-1] + b.get("dy", 0)     # last line's top: its lower ~half tucks behind his hair
            y0 = y_last - sum(heights[:-1])
        elif b["pos"] == "chest":
            y0 = 1290 + b.get("dy", 0)
        else:
            y0 = 230 + b.get("dy", 0)
        cls = "beat " + ("front" if front else "back")
        rows = []
        for li, (line, szs) in enumerate(zip(lines, sized)):
            spans = []
            for (txt, kind, t), sz in zip(line, szs):
                wid += 1
                i = f"w{wid}"
                if b.get("stair") and kind == "key":
                    letters = "".join(f'<span class="L" id="{i}l{k}" style="transform:translateY({-k * 26}px)">{esc(ch)}</span>'
                                      for k, ch in enumerate(txt))
                    spans.append(f'<span class="w {kind}" id="{i}" style="font-size:{sz}px">{letters}</span>')
                    for k in range(len(txt)):
                        js.append(f'inW("#{i}l{k}",{t + k * 0.07:.3f},1);')
                    js.append(f'tl.set("#{i}",{{opacity:1}},0);')
                else:
                    spans.append(f'<span class="w {kind}" id="{i}" style="font-size:{sz}px">{esc(txt)}</span>')
                    js.append(word_js(i, t, kind))
            rows.append(f'<div class="line" style="height:{heights[li]:.0f}px">{"".join(spans)}</div>')
        out.append(f'<div class="{cls}" id="{b["id"]}" style="top:{y0:.0f}px;color:{COL[col]};text-shadow:{SHADOW[col]}">{"".join(rows)}</div>')
        js.append(f'outB("#{b["id"]}",{b["end"]:.3f});')
    for c in spec.get("cards", []):
        out.append(card_html(c))
        js.append(card_in(c["id"], c["t"], c.get("rot", 0)) + f'outB("#{c["id"]}",{c["end"]:.3f});')
        js.extend(card_js(c))
    body_cls = {"back": "m-back", "glass": "m-glass", "front": "m-front"}[mode]
    return PAGE.replace("%BODY%", body_cls).replace("%DUR%", f"{dur:.3f}").replace("%HTML%", "\n".join(out)).replace("%JS%", "\n".join(js))


# Literal GSAP calls (not helper calls) for everything that should get a sound: real-sfx's from_hyperframes.py reads
# tween times from the page text, and a helper's arguments are invisible to it. Soft words stay on the helper: no sound.
def word_js(i, t, kind):
    if kind == "soft" or t <= 0.12:
        return f'inW("#{i}",{t:.3f},0);'
    return (f'tl.fromTo("#{i}",{{opacity:0,filter:"blur(16px)",y:22,scale:1.1}},'
            f'{{opacity:1,filter:"blur(0px)",y:0,scale:1,duration:.24,ease:"power3.out"}},{t - 0.03:.3f});')


def card_in(i, t, r):
    return (f'tl.fromTo("#{i}",{{opacity:0,scale:.82,rotation:{r - 7},y:50,filter:"blur(12px)"}},'
            f'{{opacity:1,scale:1,rotation:{r},y:0,filter:"blur(0px)",duration:.38,ease:"back.out(1.5)"}},{t:.3f});')


def card_html(c):
    k, i = c["kind"], c["id"]
    style = f'left:{c["x"]}px;top:{c["y"]}px;width:{c.get("w", 400)}px;height:{c.get("h", 400)}px'
    inner = ""
    if k == "grid100":
        dots = "".join(f'<i id="{i}d{n}"></i>' for n in range(100))
        inner = f'<div class="lab">{esc(c.get("label", "100 HORSES"))}</div><div class="dots">{dots}</div>'
    elif k == "hurdles":
        hs = c.get("heights", [70, 120, 170, 220])
        bars = "".join(f'<div class="hb"><div class="mark" id="{i}m{n}"></div><div class="bar" id="{i}b{n}" style="height:{h}px"></div>'
                       f'<div class="hl">L{n + 1}</div></div>' for n, h in enumerate(hs))
        inner = f'<div class="lab">{esc(c.get("label", "HURDLE HEIGHT"))}</div><div class="bars">{bars}</div>'
    elif k == "ticket":
        inner = (f'<div class="lab">{esc(c.get("label", "WEBINAR SEAT"))}</div><div class="price"><span id="{i}p">{esc(c.get("price", "₹99"))}</span>'
                 f'<div class="strike" id="{i}s"></div></div><div class="sub2">{esc(c.get("sub", "anyone can jump this"))}</div>')
    elif k == "meter":
        inner = (f'<div class="lab">{esc(c.get("label", "LEAD QUALITY"))}</div><div class="track"><div class="fill" id="{i}f"></div></div>'
                 f'<div class="meterlab"><span>LOW</span><span>HIGH</span></div>')
    elif k == "pills":
        ps = "".join(f'<div class="pill glass" id="{i}p{n}" style="top:{n * 150}px;left:{(n % 2) * 40}px"><span>{esc(t)}</span>'
                     f'<div class="pstrike" id="{i}s{n}"></div></div>' for n, (t, _) in enumerate(c["items"]))
        return f'<div class="cardgrp back" id="{i}" style="left:{c["x"]}px;top:{c["y"]}px">{ps}</div>'
    elif k == "chart":
        inner = (f'<div class="lab">{esc(c.get("label", "CHARGE MORE → BETTER LEADS"))}</div>'
                 f'<svg viewBox="0 0 360 220" class="ch"><path id="{i}ax" d="M10 10 V210 H350" fill="none" stroke="rgba(25,22,17,.35)" stroke-width="4"/>'
                 f'<path id="{i}ln" d="M20 200 C 110 190, 170 150, 220 100 S 300 30, 345 18" fill="none" stroke="#EA4C1F" stroke-width="10" stroke-linecap="round" pathLength="1" style="stroke-dasharray:1;stroke-dashoffset:1"/></svg>')
    return f'<div class="glass card back" id="{i}" style="{style}">{inner}</div>'


def card_js(c):
    k, i, e = c["kind"], c["id"], c.get("events", {})
    js = []
    if k == "grid100":
        js.append(f'for(let n=0;n<100;n++)tl.fromTo("#{i}d"+n,{{scale:0}},{{scale:1,duration:.18,ease:"back.out(2)"}},{c["t"] + 0.15:.3f}+n*.012);')
    if k == "hurdles":
        n = len(c.get("heights", [70, 120, 170, 220]))
        js.append(f'for(let n=0;n<{n};n++)tl.fromTo("#{i}b"+n,{{scaleY:0}},{{scaleY:1,duration:.3,ease:"back.out(1.6)"}},{c["t"] + 0.15:.3f}+n*.09);')
        for ev, at in e.items():
            if ev == "grow":
                js.append(f'for(let n=0;n<{n};n++)tl.fromTo("#{i}b"+n,{{scaleY:1}},{{scaleY:1.55,duration:.45,ease:"power3.out"}},{at:.3f}+n*.08);')
                continue
            kind, which = ev.split(":")
            for n_ in which.split(","):
                n_ = int(n_)
                if kind in ("tick", "cross", "hot"):
                    colr = {"tick": "#EA4C1F", "cross": "rgba(25,22,17,.25)", "hot": "#C23913"}[kind]
                    js.append(f'tl.fromTo("#{i}b{n_}",{{backgroundColor:"rgba(25,22,17,.78)"}},{{backgroundColor:"{colr}",duration:.2}},{at:.3f});')
                    sym = {"tick": "✓", "cross": "✕", "hot": "◆"}[kind]
                    js.append(f'document.querySelector("#{i}m{n_}").textContent="{sym}";tl.fromTo("#{i}m{n_}",{{opacity:0,scale:2}},{{opacity:1,scale:1,duration:.22,ease:"back.out(2)"}},{at:.3f});')
    if k == "ticket" and "strike" in e:
        js.append(f'tl.fromTo("#{i}s",{{scaleX:0}},{{scaleX:1,duration:.25,ease:"power2.out"}},{e["strike"]:.3f});')
    if k == "meter":
        js.append(f'tl.fromTo("#{i}f",{{width:"100%",backgroundColor:"#5C6A45"}},{{width:"{c.get("to", 12)}%",backgroundColor:"#C23913",duration:.7,ease:"power3.inOut"}},{e.get("drop", c["t"] + 0.3):.3f});')
    if k == "pills":
        for n, (t, at) in enumerate(c["items"]):
            js.append(card_in(f"{i}p{n}", at, -4 if n % 2 else 3))
        for n, at in enumerate(e.get("strikes", [])):
            js.append(f'tl.fromTo("#{i}s{n}",{{scaleX:0}},{{scaleX:1,duration:.2,ease:"power2.out"}},{at:.3f});')
    if k == "chart":
        js.append(f'tl.fromTo("#{i}ln",{{strokeDashoffset:1}},{{strokeDashoffset:0,duration:1.2,ease:"power2.inOut"}},{e.get("draw", c["t"] + 0.3):.3f});')
    return js


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="UTF-8" /><meta name="viewport" content="width=1080, height=1920" />
<title>Behind-head layer</title>
<script src="https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"></script>
<link rel="stylesheet" href="fonts/fonts.css" />
<style>
@font-face{font-family:"BH Italic";src:url(fonts/InstrumentSerif-Italic.ttf) format("truetype");font-style:normal;font-weight:400}
*{margin:0;padding:0;box-sizing:border-box}
html,body{width:1080px;height:1920px;overflow:hidden;background:transparent}
#root{position:relative;width:100%;height:100%;overflow:hidden}
.beat{position:absolute;left:0;width:1080px;display:flex;flex-direction:column;align-items:center}
.line{display:flex;align-items:baseline;justify-content:center;gap:26px;white-space:nowrap}
.w{display:inline-block;line-height:1;opacity:0}
.key{font-family:"AW Sans",sans-serif;font-weight:900;text-transform:uppercase;letter-spacing:-.025em}
.num{font-family:"AW Serif",serif;font-weight:800;letter-spacing:-.02em}
.soft{font-family:"BH Italic",serif;font-weight:400;letter-spacing:.005em}
.L{display:inline-block;opacity:0}
.glass{position:absolute;border-radius:38px;background:linear-gradient(160deg,rgba(255,255,255,.42),rgba(255,250,240,.16));
  border:2px solid rgba(255,255,255,.7);box-shadow:0 34px 70px rgba(50,24,0,.28),inset 0 2px 0 rgba(255,255,255,.85);
  padding:34px;color:#191611;font-family:"AW Sans",sans-serif;opacity:0}
.cardgrp{position:absolute;width:520px;height:460px}
.lab{font-family:"AW Sans",sans-serif;font-weight:800;font-size:30px;letter-spacing:.12em;color:#3a2f22;margin-bottom:22px}
.dots{display:grid;grid-template-columns:repeat(10,24px);gap:8px}
.dots i{display:block;width:24px;height:24px;border-radius:50%;background:#EA4C1F}
.dots i:nth-child(3n){background:#191611}.dots i:nth-child(7n){background:#fff}
.bars{display:flex;align-items:flex-end;gap:30px;height:300px;padding-top:30px}
.hb{display:flex;flex-direction:column;align-items:center;justify-content:flex-end;height:100%}
.bar{width:58px;border-radius:12px 12px 4px 4px;background:rgba(25,22,17,.78);transform-origin:50% 100%}
.mark{font-size:46px;font-weight:900;color:#EA4C1F;height:56px;opacity:0}
.hl{font-weight:800;font-size:28px;margin-top:12px;color:#3a2f22}
.price{position:relative;display:inline-block;font-family:"AW Serif",serif;font-weight:800;font-size:150px;line-height:1;color:#191611}
.strike{position:absolute;left:-10px;right:-10px;top:52%;height:14px;background:#C23913;border-radius:7px;transform-origin:0 50%;transform:scaleX(0)}
.sub2{font-family:"BH Italic",serif;font-size:46px;margin-top:14px;color:#3a2f22}
.track{height:46px;border-radius:23px;background:rgba(25,22,17,.12);overflow:hidden}
.fill{height:100%;border-radius:23px;background:#5C6A45;width:100%}
.meterlab{display:flex;justify-content:space-between;font-weight:800;font-size:28px;margin-top:14px;letter-spacing:.1em;color:#3a2f22}
.pill{padding:26px 40px;border-radius:999px;font-weight:800;font-size:48px;white-space:nowrap}
.pill span{position:relative}
.pstrike{position:absolute;left:30px;right:30px;top:50%;height:10px;margin-top:-5px;background:#C23913;border-radius:5px;transform-origin:0 50%;transform:scaleX(0)}
.ch{width:100%;height:240px}
/* layer modes: same timeline, different paint */
.m-back .front{visibility:hidden}
.m-front .back{visibility:hidden}
.m-glass .beat{visibility:hidden}
.m-glass .glass{background:#fff;border-color:#fff;box-shadow:none}
.m-glass .glass *{visibility:hidden}
.m-glass .cardgrp > :not(.glass){visibility:hidden}
</style></head>
<body class="%BODY%">
<div id="root" data-composition-id="main" data-start="0" data-width="1080" data-height="1920" data-duration="%DUR%">
%HTML%
</div>
<script>
window.__timelines = window.__timelines || {};
const tl = gsap.timeline({paused:true});
function inW(id,t,pop){
  if(t<=0.12){tl.set(id,{opacity:1},0);return;}
  tl.fromTo(id,{opacity:0,filter:"blur(16px)",y:22,scale:pop?1.1:1},{opacity:1,filter:"blur(0px)",y:0,scale:1,duration:.24,ease:"power3.out"},t-.03);
}
function outB(id,e){tl.fromTo(id,{opacity:1,filter:"blur(0px)"},{opacity:0,filter:"blur(12px)",duration:.16,ease:"power2.in",immediateRender:false},e-.16);}
function inC(id,t,r){tl.fromTo(id,{opacity:0,scale:.82,rotation:r-7,y:50,filter:"blur(12px)"},{opacity:1,scale:1,rotation:r,y:0,filter:"blur(0px)",duration:.38,ease:"back.out(1.5)"},t);}
%JS%
window.__timelines["main"] = tl;
</script>
</body></html>
"""


def main(beats, face_p, out):
    spec, face = json.load(open(beats)), json.load(open(face_p))
    for mode in ("back", "glass", "front"):
        d = os.path.join(out, mode)
        os.makedirs(os.path.join(d, "fonts"), exist_ok=True)
        for f in os.listdir(FONTS):
            shutil.copy(os.path.join(FONTS, f), os.path.join(d, "fonts", f))
        json.dump({"$schema": "https://hyperframes.heygen.com/schema/hyperframes.json", "paths": {"assets": "assets"}},
                  open(os.path.join(d, "hyperframes.json"), "w"), indent=2)
        json.dump({"id": f"bh-{mode}", "name": f"bh-{mode}"}, open(os.path.join(d, "meta.json"), "w"))
        open(os.path.join(d, "index.html"), "w").write(build(spec, face, mode))
    print("wrote", out)


if __name__ == "__main__":
    main(*sys.argv[1:4])
