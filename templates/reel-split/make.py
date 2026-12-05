"""Generates index.html for the v2 test reel: Reel Motion Style (Kallaway system, Nihar's brand).
Split screen (cream panel on top, his footage below), seam phrase captions, full-frame punch-ins with one giant word.
All times are OUTPUT seconds from words.json (a fresh transcript of the finished cut)."""
import json, html

W = json.load(open("words.json"))
DUR_VIDEO = 21.5
END = 22.6                       # 1.1 s hold on the last frame so the final word stays readable (Style L15)
FULL = [(3.22, 4.62), (20.30, END)]   # punch-ins: full frame + one giant word, no seam captions


def in_full(t):
    return any(a <= t < b for a, b in FULL)


# seam phrase captions: 2-3 words, break on punctuation, skipped inside punch-ins
groups, cur = [], []
for w in W:
    cur.append(w)
    if len(cur) == 3 or w["w"][-1] in ".,?!" and len(cur) >= 2:
        groups.append(cur); cur = []
if cur:
    groups.append(cur)
merged = []
for g in groups:
    if merged and (g[0]["s"] - merged[-1][0]["s"]) < 0.6 and len(merged[-1]) + len(g) <= 5:
        merged[-1] = merged[-1] + g
    else:
        merged.append(g)
groups = merged
caps = []
for i, g in enumerate(groups):
    s = g[0]["s"]
    e = groups[i + 1][0]["s"] if i + 1 < len(groups) else DUR_VIDEO
    if in_full(s) or in_full(s + 0.05):
        continue
    for a, b in FULL:            # never run into a punch-in
        if s < a < e:
            e = a
    if e - s < 0.15:
        continue
    caps.append((round(s, 2), round(e - s, 2), " ".join(x["w"] for x in g).lower().strip(" ,")))

cap_html = "\n".join(
    f'      <div class="cap clip" id="cap{i}" data-start="{s}" data-duration="{d}" data-track-index="9">{html.escape(t)}</div>'
    for i, (s, d, t) in enumerate(caps))


# every tween gets a literal time, so real-sfx (from_hyperframes.py) can read each moment for the SFX pass
def _layout(a, full):
    if full:
        moves = [('"#footWrap"', 'clipPath: "inset(0px 0px 0px 0px)", duration: 0.35, ease: "power3.inOut"', a),
                 ('["#foot", "#last"]', 'y: 0, duration: 0.35, ease: "power3.inOut"', a),
                 ('"#top"', 'yPercent: -100, duration: 0.35, ease: "power3.inOut"', a),
                 ('"#footShade"', 'opacity: 0, duration: 0.2', a)]
    else:
        moves = [('"#footWrap"', 'clipPath: "inset(960px 0px 0px 0px)", duration: 0.35, ease: "power3.inOut"', a),
                 ('["#foot", "#last"]', 'y: 820, duration: 0.35, ease: "power3.inOut"', a),
                 ('"#top"', 'yPercent: 0, duration: 0.35, ease: "power3.inOut"', a),
                 ('"#footShade"', 'opacity: 1, duration: 0.2', round(a + 0.15, 2))]
    return "\n".join(f"      tl.to({s}, {{ {v} }}, {w});" for s, v, w in moves)


layout_js = "\n".join(_layout(a, True) + ("\n" + _layout(b, False) if b < END else "") for a, b in FULL)
caps_js = "\n".join(f'      tl.fromTo("#cap{i}", {{ y: 14, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.14, ease: "power2.out" }}, {s});'
                     for i, (s, d, _t) in enumerate(caps))

page = f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1080, height=1920" />
    <title>business owner, free (v2, Reel Motion Style)</title>
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"></script>
    <link rel="stylesheet" href="fonts/fonts.css" />
    <style>
      :root {{ --paper:#FAF6EA; --paper2:#F2ECDD; --ink:#191611; --dim:#7A6F5C; --org:#C23913; --org2:#EA4C1F; }}
      * {{ margin:0; padding:0; box-sizing:border-box; }}
      html, body {{ width:1080px; height:1920px; overflow:hidden; background:#0b0b0b; }}
      #root {{ position:relative; width:1080px; height:1920px; overflow:hidden; background:#0b0b0b; }}
      .serif {{ font-family:"AW Serif", serif; }}
      .sans {{ font-family:"AW Sans", sans-serif; }}

      /* footage (bottom half in split mode; whole frame in punch-ins) */
      #footWrap {{ position:absolute; left:0; top:0; width:1080px; height:1920px; overflow:hidden; z-index:1; clip-path:inset(960px 0px 0px 0px); }}
      #foot, #last {{ position:absolute; left:0; top:0; width:1080px; height:1920px; object-fit:cover; }}
      #footShade {{ position:absolute; left:0; top:960px; width:1080px; height:220px; z-index:3;
        background:linear-gradient(rgba(0,0,0,0.62), rgba(0,0,0,0)); }}

      /* top panel: cream paper with a faint ink grid */
      #top {{ position:absolute; left:0; top:0; width:1080px; height:960px; z-index:2; background:var(--paper); overflow:hidden; }}
      #grid {{ position:absolute; inset:0; opacity:0.5;
        background-image:linear-gradient(rgba(25,22,17,0.07) 1px, transparent 1px), linear-gradient(90deg, rgba(25,22,17,0.07) 1px, transparent 1px);
        background-size:90px 90px; }}
      .scene {{ position:absolute; left:0; right:0; top:150px; bottom:0; display:flex; flex-direction:column; align-items:center; justify-content:center; text-align:center; color:var(--ink); }}
      .kick {{ font-family:"AW Sans"; font-weight:800; font-size:40px; letter-spacing:0.14em; color:var(--org); text-transform:uppercase; }}
      .kick::before {{ content:"◆ "; }}

      /* seam captions: orange phrases on the seam, over the top of his footage */
      .cap {{ position:absolute; left:60px; right:60px; top:990px; z-index:6; text-align:center;
        font-family:"AW Serif"; font-weight:800; font-style:italic; font-size:66px; line-height:1.05; color:var(--org2);
        text-shadow:0 3px 18px rgba(0,0,0,0.85), 0 1px 3px rgba(0,0,0,0.9); }}

      /* punch-in giant word */
      .giant {{ position:absolute; left:0; right:0; top:1180px; z-index:7; text-align:center; font-family:"AW Serif"; font-weight:900;
        font-size:250px; letter-spacing:-0.01em; color:#fff; text-shadow:0 0 40px rgba(234,76,31,0.55), 0 8px 30px rgba(0,0,0,0.7); }}
      .giant .o {{ color:var(--org2); }}
      .small {{ position:absolute; left:0; right:0; z-index:7; text-align:center; font-family:"AW Serif"; font-style:italic; font-weight:600;
        font-size:64px; color:#fff; text-shadow:0 4px 20px rgba(0,0,0,0.85); }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-width="1080" data-height="1920" data-duration="{END}">

      <div id="footWrap">
        <img id="last" class="clip" src="assets/last.jpg" data-start="21.4" data-duration="{round(END - 21.4, 2)}" data-track-index="0" />
        <video id="foot" class="clip" src="assets/base.mp4" data-start="0" data-duration="{DUR_VIDEO}" data-track-index="1" data-has-audio="true" playsinline></video>
      </div>
      <div id="footShade"></div>

      <div id="top">
        <div id="grid"></div>

        <!-- S1 hook 0-3.22: the title is complete on frame 0 (thumbnail), the accent lands on the words -->
        <section class="scene clip" id="s1" data-start="0" data-duration="3.22" data-track-index="2">
          <div class="kick" id="s1k">the rule I always say</div>
          <div class="serif" id="s1a" style="font-style:italic;font-weight:500;font-size:96px;margin-top:40px;">if you call yourself a</div>
          <div class="serif" id="s1b" style="font-weight:900;font-size:176px;line-height:0.92;margin-top:10px;text-transform:uppercase;">business<br/><span id="owner" style="position:relative;">owner<span id="ul" style="position:absolute;left:0;bottom:-10px;height:14px;width:100%;background:var(--org);transform-origin:left;"></span></span></div>
        </section>

        <!-- S2 100% 4.62-5.25 -->
        <section class="scene clip" id="s2" data-start="4.62" data-duration="0.98" data-track-index="2">
          <div class="serif" id="pct" style="font-weight:900;font-size:380px;color:var(--org);line-height:1;">0%</div>
        </section>

        <!-- S3 it's about you 5.6-10.95 -->
        <section class="scene clip" id="s3" data-start="5.6" data-duration="5.35" data-track-index="2">
          <div class="serif" id="s3a" style="font-style:italic;font-weight:500;font-size:100px;">it's not about <span id="me" style="position:relative;color:var(--dim);">me<span id="meStrike" style="position:absolute;left:-6px;right:-6px;top:52%;height:9px;background:var(--org);transform-origin:left;"></span></span></div>
          <div class="serif" id="you" style="font-weight:900;font-size:440px;line-height:0.88;color:var(--org);margin-top:20px;">YOU</div>
          <div class="serif" id="s3c" style="font-style:italic;font-weight:500;font-size:52px;color:var(--dim);margin-top:20px;">(not the answer you were looking for)</div>
        </section>

        <!-- S4 the observer 10.95-12.15 -->
        <section class="scene clip" id="s4" data-start="10.95" data-duration="1.2" data-track-index="2">
          <svg width="780" height="418" viewBox="0 0 560 300">
            <path id="eye" d="M20 150 Q280 -40 540 150 Q280 340 20 150 Z" fill="none" stroke="#191611" stroke-width="10" stroke-linejoin="round" />
            <circle id="iris" cx="280" cy="150" r="70" fill="none" stroke="#C23913" stroke-width="10" />
            <circle id="pupil" cx="280" cy="150" r="26" fill="#191611" />
          </svg>
          <div class="sans" id="obs" style="font-weight:800;font-size:76px;letter-spacing:0.1em;margin-top:30px;">THE OBSERVER <span style="color:var(--org)">= YOU</span></div>
        </section>

        <!-- S5 selling a lifestyle 12.15-16.25 -->
        <section class="scene clip" id="s5" data-start="12.15" data-duration="4.1" data-track-index="2">
          <div class="kick" id="s5k">never the intention</div>
          <div id="card" style="margin-top:40px;background:#fff;border:3px solid var(--ink);border-radius:28px;padding:70px 80px;box-shadow:10px 12px 0 var(--ink);">
            <div class="serif" style="font-weight:800;font-size:132px;position:relative;">selling a lifestyle<span id="lsStrike" style="position:absolute;left:-10px;right:-10px;top:52%;height:12px;background:var(--org);transform-origin:left;"></span></div>
          </div>
        </section>

        <!-- S6 mirror loop 16.25-20.3 -->
        <section class="scene clip" id="s6" data-start="16.25" data-duration="4.05" data-track-index="2">
          <div id="b1" class="sans" style="font-weight:800;font-size:68px;letter-spacing:0.06em;border:5px solid var(--ink);border-radius:22px;padding:30px 44px;background:#fff;">WHAT YOU SEE IN ME</div>
          <svg width="380" height="215" viewBox="0 0 300 170" style="margin:8px 0;">
            <path id="arr" d="M150 10 C 260 40, 260 120, 150 155" fill="none" stroke="#C23913" stroke-width="10" stroke-linecap="round" />
            <path id="arrHead" d="M168 136 L150 157 L176 165" fill="none" stroke="#C23913" stroke-width="10" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
          <div id="b2" class="sans" style="font-weight:800;font-size:68px;letter-spacing:0.06em;border:5px solid var(--org);border-radius:22px;padding:30px 44px;background:var(--org);color:#fff;">COMES FROM YOU</div>
        </section>
      </div>

      <!-- punch-in 1: FREE -->
      <div class="giant clip" id="g1" data-start="3.3" data-duration="1.3" data-track-index="8"><span class="o">FREE.</span></div>
      <!-- punch-in 2: coming out of YOU -->
      <div class="small clip" id="g2a" data-start="20.36" data-duration="{round(END - 20.36, 2)}" data-track-index="8" style="top:1080px;">coming out of</div>
      <div class="giant clip" id="g2" data-start="21.05" data-duration="{round(END - 21.05, 2)}" data-track-index="7"><span class="o">YOU.</span></div>

{cap_html}
    </div>

    <script>
      window.__timelines = window.__timelines || {{}};
      const tl = gsap.timeline({{ paused: true }});
      const $ = (s) => document.querySelector(s);

      // ---- layout: split <-> full (0.35 s eased moves; the footage never jumps) ----
      gsap.set(["#foot", "#last"], {{ y: 820 }});
      gsap.set(["#ul", "#meStrike", "#lsStrike"], {{ scaleX: 0, transformOrigin: "left center" }});
{layout_js}

      // ---- S1 hook: underline draws on "owner" (2.86) ----
      tl.fromTo("#s1b", {{ scale: 0.96 }}, {{ scale: 1, duration: 0.5, ease: "power2.out" }}, 0);
      tl.to("#ul", {{ scaleX: 1, duration: 0.35, ease: "power2.out" }}, 2.82);

      // ---- punch-in FREE (3.36) ----
      tl.fromTo("#g1", {{ scale: 1.35, opacity: 0 }}, {{ scale: 1, opacity: 1, duration: 0.28, ease: "back.out(2)" }}, 3.3);

      // ---- S2 100% count-up (4.08 said; shown as the panel returns) ----
      const C = {{ v: 0 }};
      tl.fromTo("#s2", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.15 }}, 4.62);
      tl.to(C, {{ v: 100, duration: 0.45, ease: "power2.out" }}, 4.66);

      // ---- S3 it's about YOU ----
      tl.fromTo("#s3a", {{ y: 30, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.35, ease: "power2.out" }}, 5.6);
      tl.to("#meStrike", {{ scaleX: 1, duration: 0.3, ease: "power2.out" }}, 6.3);
      tl.fromTo("#you", {{ scale: 1.4, opacity: 0 }}, {{ scale: 1, opacity: 1, duration: 0.35, ease: "back.out(1.8)" }}, 7.0);
      tl.fromTo("#s3c", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.4 }}, 8.2);
      tl.to("#you", {{ scale: 1.08, duration: 0.15, ease: "power2.out", yoyo: true, repeat: 1 }}, 10.56);

      // ---- S4 eye draws itself, label lands on "observer" (11.38) ----
      ["#eye", "#iris", "#arr", "#arrHead"].forEach((id) => {{ const p = $(id); const L = p.getTotalLength(); p.style.strokeDasharray = L; p.style.strokeDashoffset = L; }});
      tl.to("#eye", {{ strokeDashoffset: 0, duration: 0.45, ease: "power2.inOut" }}, 10.98);
      tl.to("#iris", {{ strokeDashoffset: 0, duration: 0.45, ease: "power2.inOut" }}, 11.2);
      tl.fromTo("#pupil", {{ scale: 0, transformOrigin: "50% 50%" }}, {{ scale: 1, duration: 0.25, ease: "back.out(2)" }}, 11.42);
      tl.fromTo("#obs", {{ y: 24, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.3, ease: "power2.out" }}, 11.36);

      // ---- S5 card, struck through on "lifestyle" (14.46) ----
      tl.fromTo("#card", {{ y: 60, opacity: 0, rotation: -2 }}, {{ y: 0, opacity: 1, rotation: 0, duration: 0.45, ease: "back.out(1.4)" }}, 12.2);
      tl.fromTo("#s5k", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.3 }}, 13.25);
      tl.to("#lsStrike", {{ scaleX: 1, duration: 0.35, ease: "power2.inOut" }}, 14.46);

      // ---- S6 what you see in me -> comes from you ----
      tl.fromTo("#b1", {{ y: -40, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.4, ease: "power2.out" }}, 17.2);
      tl.to("#arr", {{ strokeDashoffset: 0, duration: 0.55, ease: "power2.inOut" }}, 18.5);
      tl.to("#arrHead", {{ strokeDashoffset: 0, duration: 0.2, ease: "power2.inOut" }}, 19.05);
      tl.fromTo("#b2", {{ y: 40, opacity: 0, scale: 0.9 }}, {{ y: 0, opacity: 1, scale: 1, duration: 0.4, ease: "back.out(1.6)" }}, 19.25);

      // ---- punch-in YOU. ----
      tl.fromTo("#g2a", {{ opacity: 0, y: 20 }}, {{ opacity: 1, y: 0, duration: 0.3 }}, 20.4);
      tl.fromTo("#g2", {{ scale: 1.4, opacity: 0 }}, {{ scale: 1, opacity: 1, duration: 0.3, ease: "back.out(2)" }}, 21.08);

      // ---- seam captions pop in ----
{caps_js}

      tl.eventCallback("onUpdate", () => {{ $("#pct").textContent = Math.round(C.v) + "%"; }});
      tl.to({{}}, {{ duration: 0.01 }}, {END - 0.01});
      window.__timelines["main"] = tl;
    </script>
  </body>
</html>
"""
open("index.html", "w").write(page)
print(f"index.html: {len(caps)} seam captions, duration {END}s")
