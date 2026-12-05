"""Auphonic voice clean-up (official REST API, stdlib only): noise removal + levelling + -14 LUFS, no cutting.

  python3 -I auphonic.py setup                    create/update the "Dizzy Voice" presets -> auphonic.json
  python3 -I auphonic.py credits                  hours left (and whether the account is paid)
  python3 -I auphonic.py clean <in> <out.flac> [--preset NAME]   clean one file (audio or video in, FLAC out)
  python3 -I auphonic.py use <preset name>        make that preset the default

The editor calls cached_clean() on every source before transcribing/cutting, so a take is cleaned once and
every variant reuses it. Same length in and out (Auphonic's cutters are off), so word timings stay valid.
Token: Nihar saves it with  pbpaste > ~/.config/distribution-engine/auphonic_token  (never printed).
Settings (preset ids, default): ~/.config/distribution-engine/auphonic.json. Tune the sound in Auphonic's web
app (Presets -> "Dizzy Voice"); no code change needed.
"""
import hashlib, json, os, shutil, subprocess, sys, tempfile, time, urllib.error, urllib.request, uuid

CFG_DIR = os.path.expanduser("~/.config/distribution-engine")
SETTINGS = os.path.join(CFG_DIR, "auphonic.json")
API = "https://auphonic.com/api"
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "work", "audio-clean")
UA = "dizzy/1.0"

BASE = {  # natural: remove noise, even out levels, Instagram loudness. No cutting, no "studio voice" resynthesis.
    "denoise": True, "denoisemethod": "dynamic", "denoiseamount": 0,   # 0 = auto amount
    "dehum": 0, "dehumamount": 0,                                       # auto
    "filtering": True, "filtermethod": "autoeq",                        # Voice AutoEQ
    "leveler": True, "compressor": "auto", "levelerstrength": 100,
    "normloudness": True, "loudnesstarget": -14, "maxpeak": -1.0, "loudnessmethod": "dialog",
    "cutter": False, "silence_cutter": False, "filler_cutter": False, "cough_cutter": False, "music_cutter": False,
}
PRESETS = {
    "Dizzy Voice": BASE,
    "Dizzy Voice · Isolation": BASE | {"denoisemethod": "speech_isolation"},  # stronger: cafes, roads, fans
}


def token():
    return open(os.path.join(CFG_DIR, "auphonic_token")).read().strip()


def settings():
    return json.load(open(SETTINGS)) if os.path.exists(SETTINGS) else {}


def save(s):
    json.dump(s, open(SETTINGS, "w"), indent=1)
    os.chmod(SETTINGS, 0o600)


def call(method, path, body=None, raw=None, ctype=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    h = {"Authorization": f"bearer {token()}", "User-Agent": UA, "Accept": "application/json"}
    if data is not None:
        h["Content-Type"] = ctype or "application/json"
    req = urllib.request.Request(API + path, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=900) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        msg = e.read().decode(errors="ignore")[:400]
        raise RuntimeError(f"Auphonic {method} {path}: {e.code} {msg}") from None


def setup():
    s = settings()
    s.setdefault("presets", {})
    existing = {p["preset_name"]: p["uuid"] for p in call("GET", "/presets.json?minimal_data=1").get("data", [])}
    for name, alg in PRESETS.items():
        spec = {"preset_name": name, "algorithms": alg, "output_files": [{"format": "flac"}]}
        if name in existing:
            call("POST", f"/preset/{existing[name]}.json", spec)
            s["presets"][name] = existing[name]
            print("updated", name)
        else:
            s["presets"][name] = call("POST", "/presets.json", spec)["data"]["uuid"]
            print("created", name)
    s.setdefault("default", "Dizzy Voice")
    save(s)
    print("default:", s["default"])


def credits():
    d = call("GET", "/user.json")["data"]
    return float(d.get("credits") or 0)


def _multipart(fields, file_field, path):
    b = uuid.uuid4().hex
    out = []
    for k, v in fields.items():
        out.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    out.append(f'--{b}\r\nContent-Disposition: form-data; name="{file_field}"; filename="{os.path.basename(path)}"\r\n'
               f"Content-Type: application/octet-stream\r\n\r\n".encode())
    out.append(open(path, "rb").read())
    out.append(f"\r\n--{b}--\r\n".encode())
    return b"".join(out), f"multipart/form-data; boundary={b}"


def clean(src, out, preset=None, title=None):
    """Upload src's audio, run the preset, download FLAC to out. Raises on any failure."""
    s = settings()
    name = preset or s.get("default", "Dizzy Voice")
    pid = (s.get("presets") or {}).get(name)
    if not pid:
        raise RuntimeError(f"no Auphonic preset {name!r} (run: python3 -I auphonic.py setup)")
    tmp = out + ".in.flac"  # send audio only (smaller upload; video stays local)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-vn", "-c:a", "flac", "-ar", "48000", tmp], check=True)
    try:
        body, ctype = _multipart({"preset": pid, "title": title or os.path.basename(src), "action": "start"}, "input_file", tmp)
        prod = call("POST", "/simple/productions.json", raw=body, ctype=ctype)["data"]["uuid"]
    finally:
        os.remove(tmp)
    t0 = time.time()
    while True:
        st = call("GET", f"/production/{prod}/status.json")["data"]
        code = int(st.get("status", -1))
        if code == 3:
            break
        if code in (2, 9, 11, 98):
            d = call("GET", f"/production/{prod}.json")["data"]
            raise RuntimeError(f"Auphonic production failed: {d.get('error_message') or st.get('status_string')}")
        if time.time() - t0 > 1200:
            raise RuntimeError("Auphonic still processing after 20 min")
        time.sleep(5)
    return download(prod, out)


class _NoAuthOnRedirect(urllib.request.HTTPRedirectHandler):
    """The download URL redirects to file storage, which rejects a second Authorization header (400)."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None:
            new.headers.pop("Authorization", None)
            new.unredirected_hdrs.pop("Authorization", None)
        return new


def download(prod, out):
    d = call("GET", f"/production/{prod}.json")["data"]
    f = next((o for o in d.get("output_files", []) if o.get("format") == "flac"), None) or d["output_files"][0]
    req = urllib.request.Request(f["download_url"], headers={"Authorization": f"bearer {token()}", "User-Agent": UA})
    with urllib.request.build_opener(_NoAuthOnRedirect).open(req, timeout=900) as r, open(out + ".part", "wb") as fh:
        shutil.copyfileobj(r, fh)
    os.replace(out + ".part", out)
    return out


def _fingerprint(path):
    h = hashlib.sha1()
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        h.update(f.read(4 << 20))
        if size > 8 << 20:
            f.seek(-(4 << 20), 2)
            h.update(f.read())
    return f"{h.hexdigest()[:16]}-{size}"


def paid():
    """True once the account has paid credits (monthly plan or one-time). Free productions carry a watermark."""
    d = call("GET", "/user.json")["data"]
    return float(d.get("onetime_credits") or 0) > 0 or float(d.get("recharge_recurring_credits") or 0) > 0


def _seconds(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", path],
                       capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def _env(path, start, dur, rate):
    """Loudness envelope (mean |sample| per 1/rate s) of a mono 8 kHz decode."""
    import array
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, start):.3f}", "-t", f"{dur:.3f}", "-i", path, "-vn",
                          "-ac", "1", "-ar", "8000", "-f", "s16le", "-"], capture_output=True).stdout
    a = array.array("h", raw)
    n = 8000 // rate
    return [sum(abs(x) for x in a[i:i + n]) / n for i in range(0, len(a) - n + 1, n)]


def _best_lag(ref, other, lags):
    """Lag (in envelope steps) where `other` best matches `ref` (normalised correlation) and its peak/median ratio."""
    scores = []
    for k in lags:
        seg = other[k:k + len(ref)]
        if k < 0 or len(seg) < len(ref):
            scores.append(-1.0)
            continue
        num = sum(r * o for r, o in zip(ref, seg))
        den = (sum(o * o for o in seg) ** 0.5) or 1.0
        scores.append(num / den)
    i = max(range(len(scores)), key=scores.__getitem__)
    med = sorted(scores)[len(scores) // 2] or 1e-9
    return lags[i], scores[i] / med


def trim_to_source(src, cleaned, out):
    """Cut whatever Auphonic put before the voice (the free plan's spoken jingle) so the cleaned track lines up
    with the source sample-for-sample, then keep exactly the source's length. Verified at a second point."""
    d_in = _seconds(src)
    win = min(20.0, max(3.0, d_in - 2.0))
    a0 = min(1.0, max(0.0, d_in - win - 0.5))
    ref = _env(src, a0, win, 100)                                   # 10 ms steps
    lag, conf = _best_lag(ref, _env(cleaned, 0, win + 16, 100), list(range(0, 1500)))
    if conf < 1.5:
        raise RuntimeError(f"couldn't line the cleaned audio up with the source (match {conf:.2f})")
    pos = lag / 100                                                 # where source time a0 sits in the cleaned file
    ref_f = _env(src, a0, min(win, 8.0), 1000)                      # 1 ms steps, +-30 ms around the coarse match
    s0 = max(0.0, pos - 0.03)
    lag_f, _ = _best_lag(ref_f, _env(cleaned, s0, min(win, 8.0) + 0.06, 1000), list(range(0, 61)))
    offset = max(0.0, s0 + lag_f / 1000 - a0)                       # cleaned time = source time + offset
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{offset:.3f}", "-i", cleaned, "-t", f"{d_in:.3f}",
                    "-c:a", "flac", out], check=True)
    # check again in the middle of the file: must line up within 25 ms, and be the same length
    if d_in > 8:
        mid = d_in / 2 - 2
        r2, c2 = _env(src, mid, 4, 1000), _env(out, mid - 0.2, 4.4, 1000)
        drift, _ = _best_lag(r2, c2, list(range(0, 401)))
        if abs(drift - 200) > 25:
            os.remove(out)
            raise RuntimeError(f"cleaned audio drifts {drift - 200} ms from the source mid-file")
    if abs(_seconds(out) - d_in) > 0.1:
        os.remove(out)
        raise RuntimeError("cleaned audio length doesn't match the source")
    return offset


def _note(text):
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import tg  # noqa: E402
        tg.send_text(text)
    except Exception:  # noqa: BLE001
        pass


# ---------- credit-efficient cleaning (Nihar, 2026-11-28: get the most out of the free 2 h) ----------
# 1. Only the parts of a take the edit actually uses are cleaned (union of every variant's ranges, +0.3 s).
#    All trial-reel variants of one take share that one cleaning.
# 2. Everything waiting in one run goes to Auphonic as ONE job (segments joined with 1 s gaps), because Auphonic
#    bills at least 3 min per job: three 1-minute voice notes cost 3 min together instead of 9.
# 3. Cleaned audio is kept per recording (full-length track + which ranges are covered) locally AND in R2
#    (audio-clean/), so a later edit request, another variant or the other machine never pays twice.
PAD, GAP = 0.3, 1.0


def _merge(ranges):
    out = []
    for a, b in sorted([float(x), float(y)] for x, y in ranges if float(y) > float(x)):
        if out and a <= out[-1][1] + 0.05:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def _subtract(need, have):
    res = []
    for a, b in need:
        cur = a
        for c, d in have:
            if d <= cur or c >= b:
                continue
            if c > cur:
                res.append([cur, c])
            cur = max(cur, d)
            if cur >= b:
                break
        if cur < b:
            res.append([cur, b])
    return [r for r in res if r[1] - r[0] > 0.05]


def _r2():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import r2  # noqa: E402
    return r2


class _Track:
    """Full-length cleaned voice for one recording (silence where nothing is cleaned yet) + covered ranges."""

    def __init__(self, src, preset):
        self.src, self.preset = src, preset
        self.key = f"{_fingerprint(src)}-{hashlib.sha1(preset.encode()).hexdigest()[:6]}"
        self.flac = os.path.join(CACHE, self.key + ".flac")
        self.meta_path = os.path.join(CACHE, self.key + ".json")
        self.dur = _seconds(src)
        if not os.path.exists(self.meta_path):
            self._pull()
        m = json.load(open(self.meta_path)) if os.path.exists(self.meta_path) and os.path.exists(self.flac) else {}
        self.covered = m.get("covered", [])
        self.via = m.get("via", [])

    def _pull(self):  # shared cache in R2 (Mac <-> cloud, run <-> later edit run)
        try:
            r2 = _r2()
            for local, ext in ((self.meta_path, ".json"), (self.flac, ".flac")):
                url = r2.presign("GET", f"audio-clean/{self.key}{ext}", 900)
                with urllib.request.urlopen(url, timeout=600) as r, open(local + ".part", "wb") as fh:
                    shutil.copyfileobj(r, fh)
                os.replace(local + ".part", local)
        except Exception:  # noqa: BLE001  (not in R2 yet)
            for f in (self.meta_path, self.flac, self.meta_path + ".part", self.flac + ".part"):
                if os.path.exists(f):
                    os.remove(f)

    def missing(self, ranges):
        need = _merge([[max(0.0, a - PAD), min(self.dur, b + PAD)] for a, b in ranges])
        return _subtract(need, self.covered)

    def add(self, pieces, via):
        """pieces: [(start, end, cleaned_wav_of_exactly_that_length)] placed at their source times."""
        base = ["-i", self.flac] if os.path.exists(self.flac) else ["-f", "lavfi", "-t", f"{self.dur:.3f}", "-i", "anullsrc=r=48000:cl=mono"]
        ins, f = list(base), "[0:a]aformat=sample_rates=48000:channel_layouts=mono[b];"
        mix = ["[b]"]
        for i, (a, b, wav) in enumerate(pieces, 1):
            ins += ["-i", wav]
            f += f"[{i}:a]aformat=sample_rates=48000:channel_layouts=mono,adelay={a * 1000:.1f}:all=1[p{i}];"
            mix.append(f"[p{i}]")
        f += "".join(mix) + f"amix=inputs={len(mix)}:normalize=0:duration=longest,atrim=0:{self.dur:.3f}[o]"
        tmp = self.flac + ".new.flac"
        subprocess.run(["ffmpeg", "-v", "error", "-y", *ins, "-filter_complex", f, "-map", "[o]", "-c:a", "flac", tmp], check=True)
        os.replace(tmp, self.flac)
        self.covered = _merge(self.covered + [[a, b] for a, b, _ in pieces])
        self.via = sorted(set(self.via) | {via})
        json.dump({"src": os.path.basename(self.src), "duration": self.dur, "covered": self.covered, "via": self.via},
                  open(self.meta_path, "w"))
        try:  # best effort: share with the other machine / later runs
            r2 = _r2()
            r2.put(self.flac, f"audio-clean/{self.key}.flac")
            r2.put(self.meta_path, f"audio-clean/{self.key}.json")
        except Exception as e:  # noqa: BLE001
            print(f"  (couldn't share cleaned audio to R2: {e})")


def _need_hours(seconds):
    return max(3.0, seconds / 60) / 60  # Auphonic bills at least 3 min per job


def prepare(jobs, preset=None):
    """jobs: [(src, ranges)]. Cleans every not-yet-cleaned range of every source in ONE job per preset.
    Returns {src: track path or None}. Never raises."""
    name = preset or settings().get("default", "Dizzy Voice")
    os.makedirs(CACHE, exist_ok=True)
    tracks, todo = {}, []
    for src, ranges in jobs:
        try:
            t = tracks.get(src) or _Track(src, name)
            tracks[src] = t
            todo += [(t, a, b) for a, b in t.missing(ranges)]
        except Exception as e:  # noqa: BLE001
            print(f"  can't read {src}: {e}")
    todo = [x for x in todo if not _failed_recently(x[0])]
    if todo:
        _clean_batch(todo, name)
    out = {}
    for src, ranges in jobs:
        t = tracks.get(src)
        out[src] = t.flac if t and not t.missing(ranges) and os.path.exists(t.flac) else None
    return out


def _failed_recently(t):
    f = t.flac + ".failed"
    return os.path.exists(f) and time.time() - os.path.getmtime(f) < 3 * 3600


def _clean_batch(todo, name):
    tmp = tempfile.mkdtemp(prefix="dizzy-clean-")
    try:
        # join every missing segment (1 s of silence between) into one file
        ins, f, parts, offs, pos = [], "", [], [], 0.0
        for i, (t, a, b) in enumerate(todo):
            ins += ["-vn", "-i", t.src]
            f += (f"[{i}:a]atrim=start={a:.3f}:end={b:.3f},asetpts=PTS-STARTPTS,"
                  f"aresample=48000,aformat=sample_rates=48000:channel_layouts=mono[s{i}];")
            parts.append(f"[s{i}]")
            offs.append(pos)
            pos += b - a
            if i < len(todo) - 1:
                f += f"aevalsrc=0:d={GAP}:s=48000[g{i}];"
                parts.append(f"[g{i}]")
                pos += GAP
        f += "".join(parts) + f"concat=n={len(parts)}:v=0:a=1[o]"
        joined = os.path.join(tmp, "joined.flac")
        subprocess.run(["ffmpeg", "-v", "error", "-y", *ins, "-filter_complex", f, "-map", "[o]", "-c:a", "flac", joined], check=True)
        total = _seconds(joined)
        srcs = sorted({os.path.basename(t.src) for t, _, _ in todo})
        print(f"  cleaning {len(todo)} segment(s) from {len(srcs)} recording(s), {total:.0f} s in one job")
        cleaned, via = os.path.join(tmp, "cleaned.flac"), None
        why = None
        if os.environ.get("DIZZY_NO_AUPHONIC"):
            why = "is switched off"
        elif not os.path.exists(os.path.join(CFG_DIR, "auphonic_token")):
            why = "isn't set up on this machine"
        else:
            try:
                left = credits()
                if left < _need_hours(total):
                    why = f"is out of credits ({left * 60:.0f} min left, needs {_need_hours(total) * 60:.0f})"
            except Exception as e:  # noqa: BLE001
                why = f"couldn't be reached ({str(e)[:120]})"
        if not why:
            raw = os.path.join(tmp, "raw.flac")
            try:
                clean(joined, raw, name, title=f"Dizzy · {', '.join(srcs)[:80]}")
                lead = trim_to_source(joined, raw, cleaned)  # cuts the free plan's spoken jingle, re-aligned
                via = "auphonic"
                print(f"  cleaned by Auphonic ({name}{f', {lead:.2f} s jingle cut' if lead > 0.5 else ''}; "
                      f"billed {max(3.0, total / 60):.1f} min)")
            except Exception as e:  # noqa: BLE001
                why = f"failed ({str(e)[:160]})"
        if not via:
            print(f"  Auphonic {why}: falling back to the local ClearerVoice clean-up")
            try:
                sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
                import cv_clean  # noqa: E402
                cv_clean.clean(joined, cleaned)
                via = "clearervoice"
                _note(f"🎙️ Auphonic {why}, so {', '.join(srcs)[:200]} was cleaned with the local ClearerVoice setup instead.")
            except Exception as e:  # noqa: BLE001
                print(f"  AUDIO NOT CLEANED (using original): {e}")
                for t, _, _ in todo:
                    open(t.flac + ".failed", "w").write(str(e))
                _note(f"🎙️ Auphonic {why} and the local clean-up failed too ({str(e)[:120]}), so "
                      f"{', '.join(srcs)[:200]} uses the original audio.")
                return
        # split the cleaned file back and drop each piece into its recording's track
        by_track = {}
        for i, ((t, a, b), o) in enumerate(zip(todo, offs)):
            piece = os.path.join(tmp, f"p{i}.wav")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", cleaned, "-af",
                            f"atrim=start={o:.3f}:end={o + b - a:.3f},asetpts=PTS-STARTPTS", "-ac", "1", "-ar", "48000", piece], check=True)
            by_track.setdefault(t.key, (t, []))[1].append((a, b, piece))
        for t, pieces in by_track.values():
            t.add(pieces, via)
    except Exception as e:  # noqa: BLE001
        print(f"  AUDIO NOT CLEANED (using original): {e}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def cached_clean(src, preset=None, ranges=None):
    """Cleaned full-length voice track for src (cleaned where `ranges` say, default: everything), or None."""
    ranges = ranges or [[0.0, _seconds(src)]]
    return prepare([(src, ranges)], preset).get(src)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "setup":
        setup()
    elif a[0] == "credits":
        print(f"{credits():.2f} h left · {'paid plan' if paid() else 'free plan (jingle is cut automatically)'}")
    elif a[0] == "use":
        s = settings()
        if a[1] not in (s.get("presets") or {}):
            sys.exit(f"unknown preset; have: {list((s.get('presets') or {}))}")
        s["default"] = a[1]
        save(s)
        print("default:", a[1])
    elif a[0] == "clean":
        p = a[a.index("--preset") + 1] if "--preset" in a else None
        print(clean(a[1], a[2], p))
