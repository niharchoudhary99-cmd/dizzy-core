#!/usr/bin/env python3
"""The last gate before anything reaches Nihar's review queue: WATCH, LISTEN and READ the finished file.
(Nihar, 2026-12-04: "watch, listen and read every piece of content before sending it to me, fix any mistakes itself,
and keep doing that until it is mistake-free.")

Step 1, machine checks + material for your own eyes and ears:
    python3 -I tools/qa.py <file> [<file> ...] --kind trial_reel|reel|short|long|story|carousel|ad [--plan plan.json]

  WATCH  size and aspect for the kind, length, black frames, frozen picture, and 1 fps contact sheets (+ one sheet of
         every scene change) written to <file>.qa/. Look at EVERY sheet with Read.
  LISTEN audio present, loudness (-17..-11 LUFS), true peak (<= -0.5 dBTP), abrupt ending, and tools/cuts/voice_check.py
         (dead air, stutters, repeats, fillers, cut-off words).
  READ   a fresh transcript of the finished file (what he actually says in it), compared with the plan when --plan is
         given, plus the on-screen text read off the frames (OCR), run through the voice rules.
  Any FAIL: fix it, re-render, run again. Repeat until it prints MACHINE PASS.

Step 2, your sign-off, only after you have looked at every sheet, heard every flag and read the transcript and OCR:
    python3 -I tools/qa.py <file> --signoff --watched "<what you checked on screen>" --heard "<…>" --read "<…>"

de.py draft / reel refuse any media file without a passing check AND a sign-off for that exact file (sha256), so a
re-render needs a fresh check.
"""
import argparse
import datetime
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import voice_lint  # noqa: E402

VERTICAL = {"trial_reel", "reel", "short", "story"}
DUR = {"ad": (5, 180), "trial_reel": (5, 180), "reel": (5, 180), "short": (5, 180), "story": (1, 60), "long": (60, 4 * 3600)}
IMG_EXT = (".png", ".jpg", ".jpeg", ".webp")


def sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def qa_path(path):
    return path + ".qa.json"


def load(path):
    try:
        return json.load(open(qa_path(path)))
    except (OSError, ValueError):
        return None


def probe(path):
    r = sh(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate:format=duration",
            "-of", "json", path])
    j = json.loads(r.stdout or "{}")
    v = next((s for s in j.get("streams", []) if s.get("codec_type") == "video"), {})
    a = next((s for s in j.get("streams", []) if s.get("codec_type") == "audio"), None)
    return {"w": v.get("width"), "h": v.get("height"), "dur": float(j.get("format", {}).get("duration") or 0),
            "audio": a is not None}


def intervals(stderr, start_key, end_key):
    s = [float(x) for x in re.findall(start_key + r":\s*(-?[\d.]+)", stderr)]
    e = [float(x) for x in re.findall(end_key + r":\s*(-?[\d.]+)", stderr)]
    return list(zip(s, e + [None] * (len(s) - len(e))))


def watch(path, kind, info, out, fail, warn):
    w, h, dur = info["w"], info["h"], info["dur"]
    if kind in VERTICAL and (w, h) not in ((1080, 1920), (2160, 3840)):
        fail.append(f"WATCH size {w}x{h}: a {kind} must be 1080x1920 (9:16)")
    if kind == "ad" and (w, h) not in ((1080, 1920), (1080, 1350), (1080, 1080), (2160, 3840)):
        fail.append(f"WATCH size {w}x{h}: an ad must be 1080x1920, 1080x1350 or 1080x1080")
    if kind == "long" and (not w or not h or abs(w / h - 16 / 9) > 0.01 or w < 1920):
        fail.append(f"WATCH size {w}x{h}: long-form must be 16:9, at least 1920x1080")
    lo, hi = DUR.get(kind, (1, 4 * 3600))
    if not lo <= dur <= hi:
        fail.append(f"WATCH length {dur:.1f} s is outside {lo}-{hi} s for a {kind}")
    r = sh(["ffmpeg", "-v", "info", "-hide_banner", "-i", path, "-vf",
            "blackdetect=d=0.25:pix_th=0.10,freezedetect=n=0.003:d=2.5", "-an", "-f", "null", "-"])
    for s, e in intervals(r.stderr, "black_start", "black_end"):
        if e is None or e < dur - 0.6:  # a fade to black in the last 0.6 s is fine
            fail.append(f"WATCH black picture {s:.2f}-{(e or dur):.2f} s")
    for s, e in intervals(r.stderr, "freeze_start", "freeze_end"):
        warn.append(f"WATCH picture frozen {s:.2f}-{(e or dur):.2f} s: fine only for a deliberate held card; "
                    f"a frozen talking head is a render bug")
    # contact sheets: 1 frame per second, 4x3 per sheet (12 s each), plus every scene change
    per = 12
    n = max(1, int(dur // per) + 1)
    sh(["ffmpeg", "-v", "error", "-y", "-i", path, "-vf", f"fps=1,scale=360:-2,tile=4x3",
        os.path.join(out, "sheet_%02d.jpg")])
    sh(["ffmpeg", "-v", "error", "-y", "-i", path, "-vf",
        "select='gt(scene,0.25)',scale=360:-2,tile=4x3", "-vsync", "vfr", os.path.join(out, "changes_%02d.jpg")])
    sheets = sorted(f for f in os.listdir(out) if f.endswith(".jpg"))
    return [os.path.join(out, f) for f in sheets], [f"sheet_{i + 1:02d}.jpg = {i * per}-{min((i + 1) * per, int(dur) + 1)} s "
                                                    f"(1 frame per second, left to right, top to bottom)" for i in range(n)]


def listen(path, kind, info, out, fail, warn):
    if not info["audio"]:
        fail.append("LISTEN no audio track")
        return None
    r = sh(["ffmpeg", "-v", "info", "-hide_banner", "-nostats", "-i", path, "-map", "0:a:0",
            "-af", "ebur128=peak=true", "-f", "null", "-"])
    tail = r.stderr[r.stderr.rfind("Summary:"):]
    m_i = re.search(r"I:\s*(-?[\d.]+) LUFS", tail)
    m_p = re.search(r"Peak:\s*(-?[\d.]+) dBFS", tail)
    lufs = float(m_i.group(1)) if m_i else None
    peak = float(m_p.group(1)) if m_p else None
    if lufs is None or not -17 <= lufs <= -11:
        fail.append(f"LISTEN loudness {lufs} LUFS: must be about -14 (between -17 and -11)")
    if peak is not None and peak > -0.5:
        fail.append(f"LISTEN true peak {peak} dBTP: over -0.5, it will crackle on phones")
    # abrupt end: is the last 80 ms still loud (a word or the music cut off)?
    d = info["dur"]
    r = sh(["ffmpeg", "-v", "info", "-hide_banner", "-ss", f"{max(0, d - 0.08):.3f}", "-i", path, "-map", "0:a:0",
            "-af", "volumedetect", "-f", "null", "-"])
    m = re.search(r"mean_volume:\s*(-?[\d.]+) dB", r.stderr)
    if m and float(m.group(1)) > -25:
        warn.append(f"LISTEN the last 80 ms is still loud ({m.group(1)} dB): check the last word and the music "
                    f"aren't cut off; end on a breath or a fade")
    vc = os.path.join(REPO, "tools", "cuts", "voice_check.py")
    r = sh([sys.executable, "-I", vc, path], timeout=1800)
    text = (r.stdout + r.stderr).strip()
    open(os.path.join(out, "voice_check.txt"), "w").write(text)
    if r.returncode != 0:
        if "VOICE OK" not in text and ("not found" in text.lower() or "No such file" in text):
            fail.append("LISTEN voice_check could not run (whisper missing?): fix the setup, the check can't be skipped")
        else:
            fail.append("LISTEN voice_check: " + " | ".join(l.strip() for l in text.splitlines()
                                                             if l.startswith(("CONFIRMED", "pause", "dead")) or "problem" in l)[:600])
    return {"lufs": lufs, "true_peak": peak}


def norm(ws):
    return [re.sub(r"[^a-z0-9₹$%']", "", w.lower()) for w in ws if re.sub(r"[^a-z0-9₹$%']", "", w.lower())]


def read(path, kind, info, out, plan, fail, warn):
    res = {}
    if info["audio"]:
        wj = os.path.join(out, "words.json")
        r = sh([sys.executable, "-I", os.path.join(REPO, "editor.py"), "words", path, wj], cwd=REPO, timeout=1800)
        try:
            heard = [w["w"] for w in json.load(open(wj))]
        except (OSError, ValueError, KeyError, TypeError):
            heard = []
            fail.append("READ could not transcribe the finished file: " + (r.stderr or r.stdout)[-200:])
        transcript = " ".join(heard)
        open(os.path.join(out, "transcript.txt"), "w").write(transcript + "\n")
        res["transcript_words"] = len(heard)
        if plan:
            r = sh([sys.executable, "-I", os.path.join(REPO, "editor.py"), "timeline", plan], cwd=REPO)
            meant = []
            for line in r.stdout.splitlines():
                try:
                    meant += [w.get("w", "") for w in json.loads(line).get("words", [])]
                except ValueError:
                    pass
            a, b = norm(meant), norm(heard)
            if a and b:
                sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
                res["plan_match"] = round(sm.ratio(), 3)
                diffs = [f"{op}: plan '{' '.join(a[i1:i2])}' -> heard '{' '.join(b[j1:j2])}'"
                         for op, i1, i2, j1, j2 in sm.get_opcodes() if op != "equal"]
                open(os.path.join(out, "plan_vs_heard.txt"), "w").write("\n".join(diffs) + "\n")
                if sm.ratio() < 0.85:
                    fail.append(f"READ what he says in the file matches the plan only {sm.ratio():.0%}: words are missing "
                                f"or repeated (see plan_vs_heard.txt)")
                elif diffs:
                    warn.append(f"READ {len(diffs)} difference(s) between the plan and what is heard: read plan_vs_heard.txt "
                                f"(misheard words are fine, missing or doubled words are not)")
    # on-screen text: OCR of the 1 fps frames, through the voice rules (OCR is noisy, so these are warnings to look at)
    if shutil.which("tesseract"):
        fr = os.path.join(out, "frames")
        os.makedirs(fr, exist_ok=True)
        sh(["ffmpeg", "-v", "error", "-y", "-i", path, "-vf", "fps=1", os.path.join(fr, "f_%04d.png")])
        seen, lines = set(), []
        for f in sorted(os.listdir(fr)):
            t = sh(["tesseract", os.path.join(fr, f), "-", "--psm", "11"]).stdout
            for l in t.splitlines():
                l = l.strip()
                if len(l) >= 3 and l.lower() not in seen and re.search(r"[A-Za-z]{2}", l):
                    seen.add(l.lower())
                    lines.append(f"{f[2:6].lstrip('0') or '0'}s  {l}")
        shutil.rmtree(fr, ignore_errors=True)
        open(os.path.join(out, "onscreen_text.txt"), "w").write("\n".join(lines) + "\n")
        e, _ = voice_lint.lint("\n".join(l.split("  ", 1)[1] for l in lines), "slide")
        for x in e:
            if not x.startswith(("money", "banned AI-tell")):  # spoken captions follow his words; OCR mangles money
                warn.append(f"READ on-screen text (OCR, check by eye): {x}")
        res["onscreen_lines"] = len(lines)
    else:
        warn.append("READ tesseract is missing: read every caption and title on the sheets yourself")
    return res


def check_image(path, kind, out, fail, warn):
    info = probe(path)
    w, h = info["w"], info["h"]
    ok = {"carousel": {(1080, 1350), (1080, 1080)}, "story": {(1080, 1920)}}.get(kind)
    if ok and (w, h) not in ok:
        fail.append(f"WATCH image {w}x{h}: a {kind} frame must be " + " or ".join(f"{a}x{b}" for a, b in sorted(ok)))
    r = sh(["ffmpeg", "-v", "info", "-hide_banner", "-i", path, "-vf", "signalstats,metadata=print", "-f", "null", "-"])
    m = re.search(r"lavfi\.signalstats\.YMAX=(\d+).*?lavfi\.signalstats\.YMIN=(\d+)", r.stderr, re.S)
    if m and int(m.group(1)) - int(m.group(2)) < 12:
        fail.append("WATCH the image is blank (one flat colour)")
    shutil.copy(path, os.path.join(out, "frame" + os.path.splitext(path)[1]))
    if shutil.which("tesseract"):
        t = sh(["tesseract", path, "-", "--psm", "11"]).stdout
        open(os.path.join(out, "onscreen_text.txt"), "w").write(t)
    return info


def run(path, kind, plan):
    out = path + ".qa"
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    fail, warn, rep = [], [], {}
    if path.lower().endswith(IMG_EXT):
        rep["probe"] = check_image(path, kind, out, fail, warn)
        sheets, sheet_map = [os.path.join(out, f) for f in os.listdir(out) if f.startswith("frame")], []
    else:
        info = probe(path)
        rep["probe"] = info
        if not info["w"]:
            fail.append("WATCH no video stream")
            sheets, sheet_map = [], []
        else:
            sheets, sheet_map = watch(path, kind, info, out, fail, warn)
        rep["listen"] = listen(path, kind, info, out, fail, warn)
        rep["read"] = read(path, kind, info, out, plan, fail, warn)
    q = {"file": os.path.abspath(path), "sha256": sha256(path), "kind": kind,
         "machine": "FAIL" if fail else "PASS", "fail": fail, "warn": warn, "report": rep,
         "sheets": sheets, "at": datetime.datetime.now(datetime.timezone.utc).isoformat(), "signoff": None}
    json.dump(q, open(qa_path(path), "w"), indent=1)
    print(f"\n== {path}")
    for x in fail:
        print(f"  FAIL {x}")
    for x in warn:
        print(f"  warn {x}")
    print(f"  look at every sheet with Read ({len(sheets)}):")
    for s in sheets:
        print(f"    {s}")
    for m in sheet_map:
        print(f"    {m}")
    for f in ("transcript.txt", "plan_vs_heard.txt", "onscreen_text.txt", "voice_check.txt"):
        if os.path.exists(os.path.join(out, f)):
            print(f"  read: {os.path.join(out, f)}")
    print("  MACHINE PASS: now watch, listen and read, then sign off (--signoff)" if not fail
          else f"  MACHINE FAIL ({len(fail)}): fix, re-render, run again")
    return not fail


def signoff(path, a):
    q = load(path)
    if not q:
        sys.exit(f"{path}: no check yet. Run tools/qa.py on it first.")
    if q["sha256"] != sha256(path):
        sys.exit(f"{path}: the file changed since it was checked. Run tools/qa.py on it again.")
    if q["machine"] != "PASS":
        sys.exit(f"{path}: the machine check failed. Fix it and run tools/qa.py again before signing off.")
    notes = {"watched": (a.watched or "").strip(), "heard": (a.heard or "").strip(), "read": (a.read or "").strip()}
    need = ("watched", "read") if path.lower().endswith(IMG_EXT) else ("watched", "heard", "read")
    short = [k for k in need if len(notes[k]) < 20]
    if short:
        sys.exit("sign-off needs what you actually checked, in a sentence each: --" + ", --".join(short))
    q["signoff"] = notes | {"at": datetime.datetime.now(datetime.timezone.utc).isoformat()}
    json.dump(q, open(qa_path(path), "w"), indent=1)
    print(f"QA SIGNED OFF {path}")


def gate(path):
    """For de.py: None if the file passed and was signed off as it is now, else the reason."""
    q = load(path)
    if not q:
        return "never checked: run tools/qa.py on it, look at everything, fix, then --signoff"
    if q.get("sha256") != sha256(path):
        return "changed after its check: run tools/qa.py again"
    if q.get("machine") != "PASS":
        return "failed its check: " + "; ".join(q.get("fail", []))[:300]
    if not q.get("signoff"):
        return "machine check passed but you haven't signed off that you watched, heard and read it (--signoff)"
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("files", nargs="+")
    ap.add_argument("--kind", default="trial_reel")
    ap.add_argument("--plan", help="plan.json the cut was made from: compares what is heard with what was meant")
    ap.add_argument("--signoff", action="store_true")
    ap.add_argument("--watched"); ap.add_argument("--heard"); ap.add_argument("--read")
    a = ap.parse_args()
    if a.signoff:
        for f in a.files:
            signoff(f, a)
        return
    ok = all([run(f, a.kind, a.plan) for f in a.files])
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
