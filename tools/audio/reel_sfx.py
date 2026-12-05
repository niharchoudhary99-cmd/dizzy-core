"""Dizzy's SFX pass for a reel built from a HyperFrames composition, using the real-sfx skill with Dizzy's taste:
real recordings only (library ~/Movies/DE Library/SFX/real, no synthesized UI pack), no sound on caption pops, nothing
under the hook's first words, and a sparse density (talking head: the voice is the show).

  python3 -I tools/audio/reel_sfx.py <comp folder> <render.mp4> <out.mp4> [--density 3.5] [--quiet-until 1.5] [--plan] [--fresh]

Steps: from_hyperframes.py (moments from the composition's own timing) -> drop caption and hook moments ->
suggest_cues.py --ui library -> mix.py --voice-safe --target-lufs -14 (never --duck: it would dip his voice) ->
critique.py. --plan stops after printing where each sound would go. Keeps the render's voice and BGM as they are.
Work files go next to <out.mp4> in sfx_work/. Prints the critique's scoreboard; read it, then look at the cue list.
"""
import json, os, subprocess, sys

SKILL = os.path.expanduser("~/.claude/skills/real-sfx")


def run(args, ok_codes=(0,)):
    p = subprocess.run([sys.executable, *args], cwd=SKILL, capture_output=True, text=True)
    out = (p.stdout + p.stderr).strip()
    if p.returncode not in ok_codes:
        sys.exit(f"{os.path.basename(args[0])} failed:\n{out[-1500:]}")
    return out


def main(a):
    comp, video, out = (os.path.abspath(x) for x in a[:3])
    flag = lambda n, d: float(a[a.index(n) + 1]) if n in a else d
    density, quiet = flag("--density", 3.5), flag("--quiet-until", 1.5)
    work = os.path.join(os.path.dirname(out), "sfx_work")
    os.makedirs(work, exist_ok=True)
    mom = os.path.join(work, "moments.json")
    cues = os.path.join(work, "cues.json")
    if "--fresh" in a or not os.path.exists(cues):  # otherwise reuse cues.json as edited (roles, gains) since --plan
        print(run(["scripts/from_hyperframes.py", comp, "--video", video, "--out", mom]).splitlines()[0])
        d = json.load(open(mom))
        keep = [m for m in d["moments"] if m["t"] >= quiet and " cap " not in f" {m.get('hint', '')} "
                and not str(m.get("hint", "")).startswith("cap")]
        print(f"moments: {len(d['moments'])} -> {len(keep)} after dropping caption pops and the first {quiet} s")
        d["moments"] = keep
        json.dump(d, open(mom, "w"), indent=1)
        print(run(["scripts/suggest_cues.py", mom, "--out", cues, "--ui", "library", "--density", str(density),
                   "--min-gap", "1.0", "--no-layers"]).splitlines()[0])
        sheet = json.load(open(cues))   # his voice owns the low end: every SFX is high-passed so nothing muddies it
        for c in sheet["cues"]:
            role = (c.get("pick") or {}).get("role")
            c.setdefault("highpass", 220 if role in ("hit", "sub_drop") else 120)
            # he talks over almost every moment: small sounds need more level to be heard, impacts less to stay clean
            c["gain_db"] = round(c.get("gain_db", 0) + {"click": 8, "pop": 6, "chime": 4, "hit": -2, "whoosh": 2,
                                                         "sub_drop": -6}.get(role, 0), 1)
        json.dump(sheet, open(cues, "w"), indent=1)
    else:
        print(f"using the edited cue list {cues} (--fresh to rebuild it)")
    base = ["scripts/mix.py", cues, "--out", out, "--voice-safe", "--voice-depth", "light", "--sfx-trim-db", "2", "--target-lufs", "-14"]
    if "--plan" in a:
        print(run(base + ["--plan"])[-3000:])
        return
    print(run(base)[-1200:])
    stem = os.path.splitext(out)[0]
    print(run(["scripts/critique.py", f"{stem}_resolved_cues.json", f"{stem}_sfx_track.wav"], ok_codes=(0, 1, 2))[-2500:])  # FIX verdicts exit non-zero


if __name__ == "__main__":
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    main(sys.argv[1:])
