"""Listen to music tracks once and tag them for Dizzy's BGM picker. Runs in the earshot venv (CLAP model + librosa):

  ~/.venvs/earshot/bin/python -I tools/audio/music_tag.py <out.json> <track> [<track> ...] [--taste <ref.json>]

Per track: a calibrated match score (z) for each of Dizzy's 12 moods, how much it sounds like a song with a singer
(vocals_p, AudioSet singing/rapping probability; vocals_z is the CLAP version), energy_z, tempo (bpm), the second where the intro has built up (intro_end, a good "bgm_in"), and its
similarity to Nihar's taste (cosine to the centroid of his editor's tracks, from --taste). With --make-taste it
writes that centroid instead: music_tag.py <taste.json> <reference tracks...> --make-taste
"""
import json, os, sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from epidemic import MOODS  # noqa: E402  (the same 12 mood briefs everywhere)

VOCALS = "a song with a singer singing lyrics, lead vocals"
ENERGY = "high energy loud driving music with strong drums"


def main(a):
    out, files = a[0], [f for f in a[1:] if not f.startswith("--") and f != a[a.index("--taste") + 1 if "--taste" in a else -1]]
    # earshot reads wav/flac/mp3/ogg; anything else (m4a, aac, Instagram's MP4 previews) is decoded to wav first
    import subprocess, tempfile
    orig, tmp = {}, tempfile.mkdtemp()
    for k, f in enumerate(list(files)):
        if not f.lower().endswith((".wav", ".flac", ".mp3", ".ogg")):
            w = os.path.join(tmp, f"{k}.wav")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f, "-ac", "1", "-ar", "48000", w], check=True)
            orig[w] = f
            files[k] = w
    from earshot import vocab  # heavy import only here
    from earshot.models import ast
    import librosa
    tagger = ast.get()
    labels = list(tagger.labels)
    sing = [labels.index(n) for n in ("Singing", "Rapping", "Male singing", "Female singing", "Choir") if n in labels]
    v = vocab.get()
    A = vocab.embed_files(files)
    if "--make-taste" in a:
        c = A.mean(axis=0)
        json.dump({"centroid": [round(float(x), 6) for x in c / np.linalg.norm(c)], "n": len(files),
                   "from": [os.path.basename(f) for f in files]}, open(out, "w"))
        print(f"taste centroid from {len(files)} tracks -> {out}")
        return
    taste = None
    if "--taste" in a and os.path.exists(a[a.index("--taste") + 1]):
        taste = np.array(json.load(open(a[a.index("--taste") + 1]))["centroid"])
    names = list(MOODS)
    Q = v.embed_text([MOODS[m] for m in names] + [VOCALS, ENERGY])
    z = v.calibrate(A, Q)["z_q"]
    res = {}
    for i, f in enumerate(files):
        y, sr = librosa.load(f, sr=22050, mono=True, duration=240)
        bpm = float(np.atleast_1d(librosa.beat.beat_track(y=y, sr=sr)[0])[0])
        rms = librosa.feature.rms(y=y, hop_length=2048)[0]
        t = librosa.frames_to_time(np.arange(len(rms)), sr=sr, hop_length=2048)
        med = np.median(rms[rms > 0]) if (rms > 0).any() else 0
        intro = float(t[np.argmax(rms >= med * 0.8)]) if med else 0.0
        pr = np.asarray(tagger.probs_file(f))   # AudioSet tagger, max over windows: songs 0.13-0.21, instrumentals <= 0.03
        pr = pr.max(axis=0) if pr.ndim == 2 else pr
        res[f] = {"vocals_p": round(float(max(pr[i] for i in sing)), 3), "moods": {m: round(float(z[i, k]), 2) for k, m in enumerate(names)},
                  "vocals_z": round(float(z[i, len(names)]), 2), "energy_z": round(float(z[i, len(names) + 1]), 2),
                  "bpm": round(bpm), "intro_end": round(min(intro, 20.0), 1),
                  "seconds": round(len(y) / sr if len(y) / sr < 239 else librosa.get_duration(path=f), 1),
                  "taste": round(float(A[i] @ taste), 3) if taste is not None else None}
    res = {orig.get(f, f): v for f, v in res.items()}
    json.dump(res, open(out, "w"), indent=1)
    print(f"tagged {len(res)} tracks -> {out}")


if __name__ == "__main__":
    main(sys.argv[1:])
