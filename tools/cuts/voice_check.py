#!/usr/bin/env python3
"""Listen-check a FINISHED cut before it goes to Nihar (2026-12-02: he found leftover stutters and dead air in a reel
that had passed the normal transcript, because Whisper quietly smooths "you, you are" into "you are").

  python3 -I tools/cuts/voice_check.py <final.mp4|wav> [--gap 0.45]

1. Dead air: every pause longer than --gap s (silencedetect at -38 dB).
2. Verbatim pass: Whisper with a disfluency prompt, word by word, so stutters, false starts, "okay"s and cut-off words
   ("You-") show up. Flags: a phrase of 1-7 words said twice back to back, fillers, cut-off words.
3. Each flag is confirmed by transcribing just that moment again WITHOUT the prompt (the prompt alone can invent
   repeats). CONFIRMED = fix it; CHECK = look at it yourself.
Exit 1 if anything is confirmed or a pause is too long. Fix by cutting at the quiet point between the two bursts
(read the 10 ms loudness around it), then run this again on the new render until it prints VOICE OK.
"""
import json, os, re, subprocess, sys, tempfile

MODEL = os.environ.get("WHISPER_MODEL") or os.path.expanduser("~/Library/Application Support/Recordly/whisper/ggml-small.bin")
WHISPER = os.environ.get("WHISPER_CLI", "whisper-cli")
PROMPT = "Umm, uh, so, so he, he, he made, I mean, the the answer, okay, like, you know."
FILLERS = {"um", "umm", "uh", "uhh", "hmm", "okay", "ok", "erm"}


def sh(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def words(wav, t0, dur, prompt):
    d = tempfile.mkdtemp()
    seg = os.path.join(d, "s.wav")
    sh(["ffmpeg", "-v", "error", "-y", "-ss", f"{t0:.3f}", "-t", f"{dur:.3f}", "-i", wav, "-af", "apad=pad_dur=0.5", seg])
    cmd = [WHISPER, "-m", MODEL, "-l", "en", "-ml", "1", "-oj", "-of", os.path.join(d, "o"), "-f", seg]
    if prompt:
        cmd += ["--prompt", prompt]
    sh(cmd)
    try:
        j = json.load(open(os.path.join(d, "o.json")))
    except Exception:
        return []
    out = []
    for s in j.get("transcription", []):
        t = s.get("text", "").strip()
        if not t or t.startswith("["):
            continue
        out.append({"w": t, "s": t0 + s["offsets"]["from"] / 1000, "e": t0 + s["offsets"]["to"] / 1000})
    return out


def norm(w):
    return re.sub(r"[^a-z0-9']", "", w.lower())


def main():
    src = sys.argv[1]
    gap = float(sys.argv[sys.argv.index("--gap") + 1]) if "--gap" in sys.argv else 0.45
    d = tempfile.mkdtemp()
    wav = os.path.join(d, "a.wav")
    sh(["ffmpeg", "-v", "error", "-y", "-i", src, "-ac", "1", "-ar", "16000", wav])
    dur = float(sh(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", wav]).stdout.strip())
    bad = 0
    # 1. dead air
    log = sh(["ffmpeg", "-hide_banner", "-i", wav, "-af", "silencedetect=noise=-38dB:d=0.3", "-f", "null", "-"]).stderr
    for m in re.finditer(r"silence_end: ([\d.]+) \| silence_duration: ([\d.]+)", log):
        end, L = float(m.group(1)), float(m.group(2))
        if L > gap and 0.3 < end - L and end < dur - 0.3:
            print(f"DEAD AIR  {end - L:6.2f}-{end:6.2f}s  {L:.2f} s pause (keep sentence breaks under {gap} s)")
            bad += 1
    # 2. verbatim pass in overlapping chunks
    W, t = [], 0.0
    while t < dur:
        for w in words(wav, t, min(26.0, dur - t), PROMPT):
            # chunks overlap by 2 s: the overlap belongs to the previous chunk, or every word there is counted twice
            if (t == 0 or w["s"] >= t + 2.0) and (not W or w["s"] >= W[-1]["e"] - 0.05):
                W.append(w)
        t += 24.0
    toks = [(norm(w["w"]), w) for w in W if norm(w["w"])]
    flags = []
    for i, (n, w) in enumerate(toks):
        if n in FILLERS:
            flags.append((w["s"], w["e"], f'filler "{w["w"]}"'))
        if w["w"].rstrip(",.").endswith("-"):
            flags.append((w["s"], w["e"], f'cut-off word "{w["w"]}"'))
        for k in (1, 2, 3, 4, 5, 6, 7):   # a retake can be a whole phrase: "now Mir z ad didn't want, now Mir z ad didn't want"
            a = [x[0] for x in toks[i:i + k]]
            b = [x[0] for x in toks[i + k:i + 2 * k]]
            if len(b) == k and a == b and toks[i + 2 * k - 1][1]["e"] - w["s"] < 1.2 + 0.6 * k:
                flags.append((w["s"], toks[i + 2 * k - 1][1]["e"], f'repeat "{" ".join(a)} {" ".join(b)}"'))
                break
    # 3. confirm each flag without the prompt
    seen = set()
    for s, e, why in sorted(flags):
        key = round(s, 1)
        if key in seen:
            continue
        seen.add(key)
        plain = " ".join(x["w"] for x in words(wav, max(0, s - 0.4), e - s + 0.8, None))
        pn = [norm(x) for x in plain.split() if norm(x)]
        rep = any(pn[i:i + k] == pn[i + k:i + 2 * k] for k in range(1, 8) for i in range(len(pn) - 2 * k + 1))
        conf = rep or any(x in FILLERS for x in pn) or "-" in plain
        print(f"{'CONFIRMED' if conf else 'CHECK    '} {s:6.2f}-{e:6.2f}s  {why}   (plain: {plain.strip()[:60]!r})")
        bad += conf
    print("VOICE OK" if not bad else f"{bad} problem(s): fix, re-render, run again")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
