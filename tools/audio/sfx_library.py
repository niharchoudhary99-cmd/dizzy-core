"""Build (or rebuild) Dizzy's real-SFX library: real recorded CC0 / public-domain sounds from the Openverse API
(no account, no credit line needed on Instagram/YouTube), sorted into one folder per kind so the real-sfx skill can
index it as its "main" library.

  python3 -I tools/audio/sfx_library.py build [--per 6] [--cands 14]   # Mac: search, download, rank, write manifest
  python3 -I tools/audio/sfx_library.py fetch                          # cloud: download exactly the manifest's files

build: for each kind, Openverse search (license cc0,pdm, duration window), download the candidates, then (if earshot
with the listen extra is installed) rank them against the kind's description with earshot's CLAP model and keep the
best --per that also pass earshot `realness`. Writes cloud/sfx_manifest.json (url, file, sha256, licence, source page)
so a cloud run gets the same files without spending API calls. fetch: downloads what the manifest lists and checks
each sha256.

Library: ~/Movies/DE Library/SFX/real/<kind>/<slug>-<id6>.<ext>   (same path on the Mac and in the cloud)
"""
import hashlib, json, os, re, shutil, subprocess, sys, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LIB = os.path.expanduser("~/Movies/DE Library/SFX/real")
MANIFEST = os.path.join(ROOT, "cloud", "sfx_manifest.json")
API = "https://api.openverse.org/v1/audio/"
UA = {"User-Agent": "distribution-engine-sfx/1.0"}
EARSHOT = os.path.expanduser("~/.venvs/earshot/bin/earshot")

# kind: (Openverse query, min ms, max ms, what it should sound like, for ranking)
KINDS = {
    "whoosh":       ("whoosh", 250, 2500, "a clean fast air whoosh passing by"),
    "swipe":        ("swipe swoosh", 120, 1000, "a short quick swipe swoosh"),
    "whoosh-cinematic": ("cinematic whoosh", 800, 4000, "a deep cinematic whoosh transition"),
    "impact":       ("impact hit", 250, 3000, "a punchy cinematic impact hit"),
    "subdrop":      ("sub boom", 600, 5000, "a deep low sub bass boom"),
    "riser":        ("riser", 1500, 9000, "a rising tension riser building up"),
    "pop":          ("pop", 40, 600, "a single short soft pop"),
    "click":        ("mouse click", 20, 400, "a single crisp mouse click"),
    "keyboard":     ("keyboard typing", 1000, 8000, "typing on a computer keyboard"),
    "ding":         ("ding bell", 200, 3000, "a bright single ding"),
    "chime":        ("chime", 300, 4000, "a soft pleasant success chime"),
    "notification": ("notification", 150, 2000, "a phone notification sound"),
    "cash":         ("cash register", 300, 3500, "a cash register cha-ching"),
    "coins":        ("coins", 200, 3000, "coins dropping and jingling"),
    "camera":       ("camera shutter", 80, 1500, "a camera shutter click"),
    "paper":        ("paper", 200, 3000, "paper rustle or a sheet of paper moving"),
    "page-turn":    ("page turn", 200, 2000, "turning a page of a book"),
    "pen":          ("pen writing", 500, 6000, "a pen writing on paper"),
    "glitch":       ("glitch", 100, 2000, "a short digital glitch"),
    "tick":         ("clock ticking", 1000, 10000, "a clock ticking"),
    "heartbeat":    ("heartbeat", 1000, 8000, "a heartbeat"),
    "scratch":      ("record scratch", 200, 2500, "a vinyl record scratch"),
    "applause":     ("applause", 2000, 12000, "a small crowd applauding"),
    "error":        ("error buzzer", 150, 2000, "a wrong answer error buzzer"),
    "sparkle":      ("sparkle", 300, 3000, "a magical sparkle shimmer"),
    "tape-stop":    ("tape stop", 300, 3000, "a tape stop slowing down"),
    "room-tone":    ("room tone", 10000, 90000, "quiet indoor room tone"),
    "office":       ("office ambience", 10000, 120000, "office ambience with people working"),
}


def get(url, timeout=60):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout)


def search(q, lo, hi, n):
    out, page = [], 1
    while len(out) < n and page <= 5:
        qs = urllib.parse.urlencode({"q": q, "license": "cc0,pdm", "page_size": 20, "page": page})
        res = json.loads(get(API + "?" + qs, 30).read()).get("results", [])
        if not res:
            break
        out += [r for r in res if lo <= (r.get("duration") or 0) <= hi and r.get("url")
                and r.get("license") in ("cc0", "pdm")]
        page += 1
        time.sleep(0.7)  # anonymous limit is 100/min; stay polite
    return out[:n]


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def download(url, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".part"
    with get(url, 120) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f)
    os.rename(tmp, path)


def fname(r):
    slug = re.sub(r"[^a-z0-9]+", "-", (r.get("title") or "sfx").lower()).strip("-")[:40] or "sfx"
    ext = (r.get("filetype") or "mp3").replace("mp32", "mp3")
    return f"{slug}-{r['id'][:6]}.{ext}"


def rank(kind_dir, files, desc):
    """CLAP similarity to the description (earshot rank); files earshot can't hear keep their search order."""
    if not os.path.exists(EARSHOT) or not files:
        return files
    p = subprocess.run([EARSHOT, "rank", desc, *files, "--top", str(len(files)), "--json"],
                       capture_output=True, text=True, timeout=900)
    try:
        rows = json.loads(p.stdout)
        rows = rows.get("results", rows) if isinstance(rows, dict) else rows
        good = [os.path.abspath(r["path"]) for r in rows
                if not r.get("near_silent") and r.get("verdict") in ("strong", "plausible")]
        rest = [os.path.abspath(r["path"]) for r in rows if os.path.abspath(r["path"]) not in good
                and not r.get("near_silent") and r.get("verdict") != "no match"]
        print(f"  {os.path.basename(kind_dir)}: {len(good)} strong/plausible of {len(rows)}", file=sys.stderr)
        return [f for f in good + rest if f in files]   # near-silent and "no match" files are never kept
    except (ValueError, AttributeError, TypeError):
        print(f"  (rank output unreadable for {os.path.basename(kind_dir)}; keeping search order)", file=sys.stderr)
        return files


def build(per=6, cands=14):
    manifest = []
    for kind, (q, lo, hi, desc) in KINDS.items():
        d = os.path.join(LIB, kind)
        rs = search(q, lo, hi, cands)
        paths = {}
        for r in rs:
            p = os.path.join(d, fname(r))
            try:
                if not os.path.exists(p):
                    download(r["url"], p)
                paths[os.path.abspath(p)] = r
            except Exception as e:  # dead link: skip it
                print(f"  skip {r['id'][:6]} ({e})", file=sys.stderr)
        keep = rank(d, list(paths), desc)[:per]
        for p in list(paths):
            if p not in keep:
                os.remove(p)
        for p in keep:
            r = paths[p]
            manifest.append({"kind": kind, "file": os.path.relpath(p, LIB), "url": r["url"], "sha256": sha(p),
                             "title": r.get("title"), "creator": r.get("creator"), "license": r.get("license"),
                             "source": r.get("foreign_landing_url"), "provider": r.get("source"),
                             "seconds": round((r.get("duration") or 0) / 1000, 2)})
        print(f"{kind}: {len(keep)} kept of {len(rs)} found")
    json.dump(manifest, open(MANIFEST, "w"), indent=1)
    print(f"{len(manifest)} sounds -> {LIB}; manifest {MANIFEST}")


def fetch():
    ok = bad = 0
    for m in json.load(open(MANIFEST)):
        p = os.path.join(LIB, m["file"])
        if os.path.exists(p) and sha(p) == m["sha256"]:
            ok += 1
            continue
        try:
            download(m["url"], p)
            if sha(p) != m["sha256"]:
                os.remove(p)
                raise ValueError("sha256 differs")
            ok += 1
        except Exception as e:
            bad += 1
            print(f"  missing {m['file']} ({e})", file=sys.stderr)
    gen = os.path.join(ROOT, "assets", "sfx-earshot")   # kinds Openverse had nothing good for, made by earshot
    for d, _, fs in os.walk(gen):
        for f in fs:
            dst = os.path.join(LIB, os.path.relpath(os.path.join(d, f), gen))
            if not os.path.exists(dst):
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy(os.path.join(d, f), dst)
            ok += 1
    print(f"sfx library: {ok} ready, {bad} missing -> {LIB}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "build":
        a = sys.argv[2:]
        build(int(a[a.index("--per") + 1]) if "--per" in a else 6, int(a[a.index("--cands") + 1]) if "--cands" in a else 14)
    elif cmd == "fetch":
        fetch()
    else:
        sys.exit(__doc__)
