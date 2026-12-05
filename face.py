"""Keep Nihar's face in the 9:16 frame when the take is landscape (16:9).

Why (Nihar, 2026-11-28, #49/#51): "the framing of the video is completely off, it is not moving with me and not
keeping my face in the centre of the frame". The editor used a fixed centre crop, so when he stood left of frame
half his face was cut off.

How: sample each kept range at 4 fps, find every face (YuNet from assets/models; OpenCV's Haar cascades as fallback),
follow the SAME person from frame to frame (nearest to where he just was, his usual size), then plan a camera-operator style crop: hold still while his face stays
near the centre of the crop, and ease over (0.6 s) when he moves away and stays there. The result is an ffmpeg
crop expression per range, used by editor.py render.

  python3 -I face.py track <video> <start> <end>      print the face samples and the crop plan for one range

OpenCV runs in its own venv (~/.cache/dizzy-face), built on first use on the Mac or a cloud machine.
"""
import hashlib, json, os, struct, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.expanduser("~/.cache/dizzy-face")
PY = os.path.join(BASE, "venv", "bin", "python")
OPENCV = "opencv-python-headless==4.12.0.88"
FPS = 4            # samples per second
SMALL = 480        # analysis width (px)
DEAD = 0.22        # stay still while the face is within this share of the crop width from the crop centre
HOLD = 1.0         # ...and only move once it has been outside that for this long (s)
EASE = 0.8         # pan duration (s)
MED = 9            # median window in samples (~2 s): sways and stray detections don't move the camera


def _sh(cmd, timeout=900):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(f"{os.path.basename(cmd[0])} failed: {(r.stderr or r.stdout)[-400:]}")
    return r.stdout


def ensure():
    """Python that has OpenCV: this one if it already does (the cloud bootstrap installs it), else our own venv."""
    if subprocess.run([sys.executable, "-c", "import cv2"], capture_output=True).returncode == 0:
        return sys.executable
    if os.path.exists(PY):
        return PY
    os.makedirs(BASE, exist_ok=True)
    try:
        _sh([sys.executable, "-m", "venv", os.path.join(BASE, "venv")], 300)
    except RuntimeError:  # Ubuntu images can ship without ensurepip
        _sh(["sudo", "-n", "apt-get", "install", "-y", "-qq", "python3-venv"], 600)
        _sh([sys.executable, "-m", "venv", os.path.join(BASE, "venv")], 300)
    _sh([PY, "-m", "pip", "install", "-q", "--disable-pip-version-check", OPENCV], 1200)
    return PY


# ---------- worker (runs inside the venv) ----------
def _worker(src, ranges):
    import cv2  # noqa: E402
    import numpy as np  # noqa: E402
    yunet_path = os.path.join(HERE, "assets", "models", "yunet.onnx")
    yunet = cv2.FaceDetectorYN.create(yunet_path, "", (SMALL, 270), 0.6) if os.path.exists(yunet_path) and hasattr(cv2, "FaceDetectorYN") else None
    front = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    prof = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_profileface.xml")
    out = []
    for a, b in ranges:
        p = subprocess.Popen(["ffmpeg", "-v", "error", "-hwaccel", "auto", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", src, "-an",
                              "-vf", f"fps={FPS},scale={SMALL}:-2", "-f", "image2pipe", "-vcodec", "bmp", "-"],
                             stdout=subprocess.PIPE)
        samples, i, aspect = [], 0, None
        while True:
            head = p.stdout.read(6)
            if len(head) < 6:
                break
            size = struct.unpack("<I", head[2:6])[0]
            img = cv2.imdecode(np.frombuffer(head + p.stdout.read(size - 6), np.uint8), cv2.IMREAD_COLOR)
            h, w = img.shape[:2]
            aspect = w / h
            faces = []
            if yunet is not None:  # copes with low light and half-profile
                yunet.setInputSize((w, h))
                f = yunet.detect(img)[1]
                faces = [] if f is None else [tuple(int(v) for v in r[:4]) for r in f]
            if not faces:  # Haar fallback: frontal + both profiles
                g = cv2.equalizeHist(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
                mn = (int(h * 0.08), int(h * 0.08))
                faces = list(front.detectMultiScale(g, 1.1, 5, minSize=mn)) + list(prof.detectMultiScale(g, 1.1, 5, minSize=mn))
                faces += [(w - x - fw, y, fw, fh) for (x, y, fw, fh) in prof.detectMultiScale(cv2.flip(g, 1), 1.1, 5, minSize=mn)]
            # every candidate goes to the planner, which keeps following the same person, so a face in a poster
            # or mural behind him never steals the frame when he turns side-on (0189, 2026-11-28)
            cx = [[round((x + fw / 2) / w, 4), round(fh / h, 4)] for (x, y, fw, fh) in faces]
            samples.append([round(i / FPS, 3), cx])
            i += 1
        p.wait()
        out.append({"range": [a, b], "aspect": aspect, "samples": samples})
    print(json.dumps(out))


# ---------- planning (system python) ----------
def track(src, ranges, cache_dir=None):
    """Face samples for each (start, end) range of src. Cached per file + ranges."""
    key = hashlib.sha1(json.dumps([os.path.abspath(src), os.path.getsize(src) if os.path.exists(src) else 0,
                                   ranges]).encode()).hexdigest()[:16]
    cache = os.path.join(cache_dir or os.path.join(HERE, "work", "face-cache"), f"{key}.json")
    if os.path.exists(cache):
        return json.load(open(cache))
    py = ensure()
    res = json.loads(_sh([py, "-I", os.path.abspath(__file__), "_worker", src, json.dumps(ranges)], 3600))
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    json.dump(res, open(cache, "w"))
    return res


JUMP = 0.12        # a face this far (share of frame width) from where he just was is someone/something else...
JUMP_HOLD = 2.0    # ...unless he really moved there: it stays put for this long (s)


def pick(samples):
    """[(t, [[cx, h], ...])] -> [(t, cx | None)]: follow ONE person. Ignore faces much smaller than his usual size,
    take the candidate nearest to where he just was, and only accept a big jump if it holds for JUMP_HOLD."""
    if samples and (samples[0][1] is None or isinstance(samples[0][1], (int, float))):
        return [(t, c) for t, c in samples]  # older cache format: one best face per sample
    big = sorted(max(h for _, h in c) for _, c in samples if c)
    if not big:
        return [(t, None) for t, _ in samples]
    ref = big[len(big) // 2]
    valid = [(t, [x for x, h in c if h >= 0.55 * ref]) for t, c in samples]
    start = sorted(max(((x, h) for x, h in c if h >= 0.55 * ref), key=lambda q: q[1])[0]
                   for _, c in samples[:FPS * 3] if any(h >= 0.55 * ref for _, h in c)) or [0.5]
    last = start[len(start) // 2]
    out, pending = [], []
    for t, c in valid:
        if not c:
            out.append((t, None))
            continue
        x = min(c, key=lambda v: abs(v - last))
        if abs(x - last) <= JUMP:
            last, pending = x, []
            out.append((t, x))
            continue
        pending.append((t, x))
        xs = sorted(v for _, v in pending)
        if pending[-1][0] - pending[0][0] >= JUMP_HOLD and xs[-1] - xs[0] < 0.08:  # he really moved
            last, pending = xs[len(xs) // 2], []
            out.append((t, last))
        else:
            out.append((t, None))
    return out


def plan_path(samples, crop_share):
    """Keyframes [(t, cx)] for the crop centre (0-1 of the frame width): still, then an eased pan when he moves.
    crop_share = crop width / frame width (e.g. 1080/3413 = 0.32 for a 16:9 take)."""
    samples = pick(samples)
    pts = [(t, c) for t, c in samples if c is not None]
    if not pts:
        return [(0.0, 0.5)]
    # fill gaps with the last seen position, then a ~2 s median against sway and stray detections
    filled, last = [], pts[0][1]
    for t, c in samples:
        last = c if c is not None else last
        filled.append((t, last))
    med = []
    for i, (t, _) in enumerate(filled):
        win = sorted(c for _, c in filled[max(0, i - MED // 2):i + MED // 2 + 1])
        med.append((t, win[len(win) // 2]))
    dead = DEAD * crop_share
    cur = med[0][1]
    keys, out_since = [(0.0, cur)], None
    for t, c in med:
        if abs(c - cur) > dead:
            out_since = t if out_since is None else out_since
            if t - out_since >= HOLD:
                t0 = max(t, keys[-1][0] + 0.01)
                tgt = sum(x for tt, x in med if out_since <= tt <= t) / max(1, sum(1 for tt, _ in med if out_since <= tt <= t))
                keys += [(round(t0, 3), cur), (round(t0 + EASE, 3), round(tgt, 4))]  # settle on where he stayed
                cur, out_since = tgt, None
        else:
            out_since = None
    return keys


def crop_expr(keys, out_w=1080):
    """ffmpeg crop x for a frame scaled to height 1920: centre follows the keyframes, clamped inside the frame."""
    if len(keys) == 1:
        cx = f"{keys[0][1]:.4f}"
    else:
        cx = f"{keys[-1][1]:.4f}"
        for (t0, x0), (t1, x1) in reversed(list(zip(keys, keys[1:]))):
            span = max(t1 - t0, 0.001)
            # smoothstep ease between keyframes: a pan, not a jump
            u = f"min(max((t-{t0:.3f})/{span:.3f},0),1)"
            cx = f"if(lt(t,{t1:.3f}),{x0:.4f}+({x1 - x0:.4f})*({u})*({u})*(3-2*({u})),{cx})"
    return f"min(max(({cx})*iw-{out_w / 2:.0f},0),iw-{out_w})"


def crops_for(src, ranges, out_w=1080, out_h=1920, cache_dir=None):
    """For a landscape source: one ffmpeg 'scale+crop' filter per range that keeps his face in frame.
    Returns None for portrait sources (nothing to follow) or if tracking fails (caller keeps the centre crop)."""
    try:
        res = track(src, [[round(a, 3), round(b, 3)] for a, b in ranges], cache_dir)
    except Exception as e:  # noqa: BLE001
        print(f"face tracking failed, using the centre crop: {e}", file=sys.stderr)
        return None
    out = []
    for r in res:
        aspect = r.get("aspect") or 0
        if not aspect or aspect <= out_w / out_h * 1.05:  # already vertical (or unreadable): keep the plain fit
            out.append(None)
            continue
        share = out_w / (out_h * aspect)
        keys = plan_path(r["samples"], share)
        out.append({"filter": f"scale=-2:{out_h},crop={out_w}:{out_h}:x='{crop_expr(keys, out_w)}':y=0",
                    "keys": keys, "found": sum(1 for _, c in pick(r["samples"]) if c is not None), "n": len(r["samples"])})
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "_worker":
        _worker(a[1], json.loads(a[2]))
    elif a[0] == "track":
        res = crops_for(a[1], [(float(a[2]), float(a[3]))])
        print(json.dumps(res, indent=1) if res else "portrait source or tracking failed: centre crop")
