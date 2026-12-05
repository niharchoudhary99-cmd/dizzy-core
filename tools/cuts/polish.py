"""polish.py <plan.json> [--write] [--maxgap 0.30]: run youtube-edit's audio-based cut cleaners on a Dizzy reel plan.

Why (Nihar, 2026-11-28, #35/#39/#45/#47/#52): words clipped, sentences cut midway, silences and stammers left in.
Whisper's word times can't fix that; these youtube-edit scripts look at the SOUND of every cut:
  tighten-cut.py   trims heads/tails to the audible speech, and splits a range at inner silences over --maxgap
  sliver.py --fix  drops breath / tail fragments; moves heads/tails that carry a sliver of a dropped word
  edge-audit.py    moves any edge that starts or ends while sound is playing (a chopped word) into the nearest quiet
                   10 ms, in the direction that never loses a kept word; drops leftover fragments
Each variant's hook ranges and the body are polished separately (so hooks stay hooks). The noise floor of the take is
measured first, so cafe/road takes don't count room noise as speech. --write saves the result into the plan
(the original goes to plan.orig.json); without it, it only reports.

Runs the scripts with a Python that has numpy (face.py's OpenCV venv, or the system one in the cloud).
"""
import json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SK = os.path.expanduser("~/.claude/skills/youtube-edit/scripts")
sys.path.insert(0, ROOT)
import face  # noqa: E402  (its ensure() gives a python with numpy)


def sh(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"{os.path.basename(cmd[1] if len(cmd) > 1 else cmd[0])}: {(r.stderr or r.stdout)[-400:]}")
    return r.stdout.strip()


def noise_threshold(py, wav, ranges):
    """10 ms RMS that counts as sound: 3x the take's quiet floor (10th percentile inside the kept ranges), at least 40."""
    code = ("import sys,json,wave,numpy as np\n"
            "w=wave.open(sys.argv[1]);sr=w.getframerate();x=np.frombuffer(w.readframes(w.getnframes()),np.int16).astype(float)\n"
            "fr=sr//100;n=len(x)//fr;r=np.sqrt((x[:n*fr].reshape(n,fr)**2).mean(1))\n"
            "idx=np.concatenate([np.arange(int(a*100),min(n,int(b*100))) for a,b in json.loads(sys.argv[2])])\n"
            "print(max(40.0,3*float(np.percentile(r[idx],10))) if len(idx) else 40.0)")
    return float(sh([py, "-c", code, wav, json.dumps(ranges)]))


def restore_speech(py, wav, original, kept, thr):
    """Safety net (2026-11-29: "you should | be free" lost "be free"): any stretch the cleaners removed from inside an
    original range that holds >= 0.15 s of speech energy goes back in, padded 0.08 s. Silences stay cut."""
    code = ("import sys,json,wave,numpy as np\n"
            "w=wave.open(sys.argv[1]);sr=w.getframerate();x=np.frombuffer(w.readframes(w.getnframes()),np.int16).astype(float)\n"
            "fr=sr//100;n=len(x)//fr;r=np.sqrt((x[:n*fr].reshape(n,fr)**2).mean(1));thr=float(sys.argv[2])\n"
            "orig=json.loads(sys.argv[3]);kept=json.loads(sys.argv[4]);add=[]\n"
            "covered=np.zeros(n,bool)\n"
            "for a,b in kept: covered[int(a*100):int(b*100)+1]=True\n"
            "for a,b in orig:\n"
            "  i=int(a*100)\n"
            "  while i<min(n,int(b*100)):\n"
            "    if not covered[i] and r[i]>thr:\n"
            "      j=i\n"
            "      while j<min(n,int(b*100)) and not covered[j] and (r[j]>thr or (j+5<n and r[j:j+5].max()>thr)): j+=1\n"
            "      if j-i>=15: add.append([round(max(a,i/100-0.08),3),round(min(b,j/100+0.08),3)])\n"
            "      i=j\n"
            "    i+=1\n"
            "print(json.dumps(add))")
    add = json.loads(sh([py, "-c", code, wav, str(thr), json.dumps(original), json.dumps(kept)]))
    if not add:
        return kept, 0
    merged = []
    for a, b in sorted(kept + add):  # merge overlaps / touching pieces
        if merged and a <= merged[-1][1] + 0.02:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return merged, len(add)


def polish(py, wav, transcript, ranges, maxgap, thr, work, tag):
    if not ranges:
        return ranges, ""
    cl = os.path.join(work, f"{tag}.json")
    json.dump({"kept": [{"start": a, "end": b} for a, b in ranges]}, open(cl, "w"))
    tight = os.path.join(work, f"{tag}-tight.json")
    sh([py, os.path.join(SK, "tighten-cut.py"), "--audio", wav, "--cut-list", cl, "--out", tight,
        "--threshold", f"{thr:.0f}", "--maxgap", str(maxgap)])
    sh([py, os.path.join(SK, "sliver.py"), "--cut-list", tight, "--audio", wav, "--fix"])
    sh([py, os.path.join(SK, "edge-audit.py"), "--audio", wav, "--cut-list", tight, "--transcript", transcript, "--fix"])
    left = sh([py, os.path.join(SK, "edge-audit.py"), "--audio", wav, "--cut-list", tight, "--transcript", transcript])
    kept = [[k["start"], k["end"]] for k in json.load(open(tight))["kept"]]
    kept, restored = restore_speech(py, wav, ranges, kept, thr)
    issues = [ln.strip() for ln in left.splitlines() if any(k in ln for k in ("mid-sound", "fragment", "starts", "ends"))]
    note_r = f" (put back {restored} speech piece(s) the cleaners had dropped)" if restored else ""
    return kept, ("OK: every edge sits in quiet" + note_r if not issues else
                  "STILL WRONG (no quiet spot to move to: move this cut to a sentence end, then run again):\n    " + "\n    ".join(issues))


def main():
    a = sys.argv[1:]
    plan_path, write = a[0], "--write" in a
    maxgap = float(a[a.index("--maxgap") + 1]) if "--maxgap" in a else 0.30
    if not os.path.isdir(SK):
        sys.exit("youtube-edit skill not found at ~/.claude/skills/youtube-edit")
    plan = json.load(open(plan_path))
    py = face.ensure()
    work = tempfile.mkdtemp(prefix="polish-")
    wav = os.path.join(work, "audio.wav")
    # the cleaned voice (same length as the source) when it exists: room noise is already gone, so edges are clearer
    src = plan["source"]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-vn", "-ac", "1", "-ar", "48000", "-c:a", "pcm_s16le", wav], check=True)
    words = json.load(open(plan["words"])) if plan.get("words") else []
    transcript = os.path.join(work, "transcript.json")
    json.dump([{"start": w["s"], "end": w["e"], "text": w["w"]} for w in words], open(transcript, "w"))
    all_ranges = [list(r) for r in plan["body"]]
    for v in plan["variants"]:
        h = v.get("hook") or []
        all_ranges += h if h and isinstance(h[0], list) else ([h] if h else [])
    thr = noise_threshold(py, wav, all_ranges)
    before = sum(b - a_ for a_, b in plan["body"])
    body, note = polish(py, wav, transcript, plan["body"], maxgap, thr, work, "body")
    print(f"body: {len(plan['body'])} ranges {before:.1f}s -> {len(body)} ranges {sum(b - a_ for a_, b in body):.1f}s | {note}")
    plan["body"] = body
    for v in plan["variants"]:
        h = v.get("hook") or []
        hr = h if h and isinstance(h[0], list) else ([h] if h else [])
        if hr:
            new, note = polish(py, wav, transcript, hr, maxgap, thr, work, f"hook-{v['name']}")
            print(f"hook {v['name']}: {sum(b - a_ for a_, b in hr):.1f}s -> {sum(b - a_ for a_, b in new):.1f}s | {note}")
            v["hook"] = new
    # guard: a hook that ran straight into the body must not overlap it after the edges moved (repeated words)
    for v in plan["variants"]:
        if v.get("hook") and body and v["hook"][-1][1] > body[0][0] and v["hook"][-1][0] < body[0][0]:
            v["hook"][-1][1] = body[0][0]
    print(f"(speech threshold {thr:.0f} RMS)")
    # stammers / repeats inside what's kept ("the the", "I- I", a restarted line): candidates only, judge each in context
    kept_all = [r for v in plan["variants"] for r in (v.get("hook") or [])] + body
    kw = [{"text": w["w"], "start": w["s"], "end": w["e"]} for w in words
          if any(a_ - 0.05 <= w["s"] < b for a_, b in kept_all)]
    if kw and shutil.which("node"):
        kt = os.path.join(work, "kept-words.json")
        json.dump(kw, open(kt, "w"))
        r = subprocess.run([py, os.path.join(SK, "stutter-scan.py"), "--transcript", kt, "--out-dir", os.path.join(work, "cand")],
                           capture_output=True, text=True)
        out = (r.stdout or r.stderr).strip()
        first = out.splitlines()[0] if out else ""
        print("stammer check (source times; emphatic repeats like 'never, never' stay):", first)
        if not first.startswith("candidates: 0"):
            print("\n".join("    " + ln for ln in out.splitlines()[1:40]))
    if write:
        shutil.copy(plan_path, os.path.splitext(plan_path)[0] + ".orig.json")
        json.dump(plan, open(plan_path, "w"), indent=1)
        print(f"wrote {plan_path} (original kept as .orig.json)")
    shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
