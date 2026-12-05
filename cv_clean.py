"""Local fallback voice clean-up when Auphonic can't run (out of credits, down, any error).

Nihar's finalised local setup = the clean-audio skill's "cv" mode (ranked #1 in his 2026-10-18 blind test round 1,
~5 s per 100 s on the Mac): ClearerVoice MossFormer2 48K, then the skill's light mastering (high-pass, small EQ,
gentle 2.5:1 compression). The skill's final dynamic loudnorm is left out on purpose: the editor sets loudness with
plain gain (he called a dynamic loudnorm pass "highly processed" on 2026-11-23). The slow "studio" mode is not used
(his call, 2026-11-28).

  python3 -I cv_clean.py <in audio/video> <out.flac>

Mac: uses the existing ~/audio-enhance venv + checkpoints. Cloud: first use builds a CPU venv in ~/.cache/dizzy-cv
(a few minutes, only when the fallback is actually needed) and pulls the checkpoint from R2 models/.
"""
import os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
MAC_BASE = os.path.expanduser("~/audio-enhance")
CLOUD_BASE = os.path.expanduser("~/.cache/dizzy-cv")
MODEL = "MossFormer2_SE_48K"
CKPT_FILES = ("last_best_checkpoint", "last_best_checkpoint.pt")
MASTER = ("highpass=f=80,equalizer=f=250:t=q:w=1:g=-1.5,equalizer=f=3500:t=q:w=1:g=1.5,"
          "acompressor=threshold=-20dB:ratio=2.5:attack=15:release=150:makeup=2")


def _has_ckpt(base):
    return all(os.path.exists(os.path.join(base, "checkpoints", MODEL, f)) for f in CKPT_FILES)


def _sh(cmd, timeout=1800):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(f"{os.path.basename(cmd[0])} failed: {(r.stderr or r.stdout)[-400:]}")


def ensure():
    """(python, base) for ClearerVoice, installing it on a cloud machine the first time."""
    mac_py = os.path.join(MAC_BASE, "clearer", "bin", "python")
    if os.path.exists(mac_py) and _has_ckpt(MAC_BASE):
        return mac_py, MAC_BASE
    py = os.path.join(CLOUD_BASE, "venv", "bin", "python")
    if not os.path.exists(py):
        os.makedirs(CLOUD_BASE, exist_ok=True)
        try:
            _sh([sys.executable, "-m", "venv", os.path.join(CLOUD_BASE, "venv")], 300)
        except RuntimeError:  # Ubuntu images can ship without ensurepip
            _sh(["sudo", "-n", "apt-get", "install", "-y", "-qq", "python3-venv"], 600)
            _sh([sys.executable, "-m", "venv", os.path.join(CLOUD_BASE, "venv")], 300)
        pip = [py, "-m", "pip", "install", "-q", "--disable-pip-version-check"]
        _sh(pip + ["torch", "torchaudio", "torchvision", "--index-url", "https://download.pytorch.org/whl/cpu"], 1800)
        _sh(pip + ["clearvoice==0.1.2"], 1800)
    if not _has_ckpt(CLOUD_BASE):
        sys.path.insert(0, HERE)
        import r2  # noqa: E402
        d = os.path.join(CLOUD_BASE, "checkpoints", MODEL)
        os.makedirs(d, exist_ok=True)
        for f in CKPT_FILES:
            _sh(["curl", "-sfL", "-o", os.path.join(d, f), r2.presign("GET", f"models/{MODEL}/{f}", 3600)], 1200)
    return py, CLOUD_BASE


def _seconds(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", path],
                       capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def clean(src, out):
    py, base = ensure()
    tmp = tempfile.mkdtemp(prefix="dizzy-cv-")
    try:
        wav, cvw = os.path.join(tmp, "orig.wav"), os.path.join(tmp, "cv.wav")
        _sh(["ffmpeg", "-v", "error", "-y", "-i", src, "-vn", "-ac", "1", "-ar", "48000", wav])
        _sh([py, "-I", os.path.join(HERE, "tools", "cv_run.py"), base, wav, cvw], 3600)
        d_in = _seconds(src)
        _sh(["ffmpeg", "-v", "error", "-y", "-i", cvw, "-af", f"{MASTER},apad", "-t", f"{d_in:.3f}",
             "-ar", "48000", "-c:a", "flac", out + ".part.flac"])
        if abs(_seconds(out + ".part.flac") - d_in) > 0.1:
            raise RuntimeError("cleaned length doesn't match the source")
        os.replace(out + ".part.flac", out)
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    print(clean(sys.argv[1], sys.argv[2]))
