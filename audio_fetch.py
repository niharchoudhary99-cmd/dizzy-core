"""Find and download music / sound effects for edits — the brain calls this itself.

  python3 audio_fetch.py music "<mood words>" [--min 30] [--max 300] [--allow-by]
  python3 audio_fetch.py sfx "<name>"            e.g. whoosh, impact, riser, pop, click, typing

Sources (Openverse API, WordPress Foundation; no account):
  - music: CC0 / public domain first (Freesound). No credit needed — safe for Instagram.
  - --allow-by: Jamendo CC BY tracks as a fallback; prints the credit line that MUST go in the caption.
  - sfx: the 19 bundled HyperFrames sounds first, then CC0 Freesound.
Files land in ~/Movies/DE Library/Music or /SFX with a .json sidecar (title, creator, license, source page).
Prints the local path (and "CREDIT: …" when one is required).
"""
import json, os, re, shutil, sys, urllib.parse, urllib.request

LIB = os.path.expanduser("~/Movies/DE Library")
BUNDLED = os.path.expanduser("~/.claude/skills/media-use/audio/assets/sfx")
API = "https://api.openverse.org/v1/audio/"
UA = {"User-Agent": "distribution-engine-media/1.0"}


def search(q, license_, category=None, n=20):
    params = {"q": q, "license": license_, "page_size": n}
    if category:
        params["category"] = category
    req = urllib.request.Request(API + "?" + urllib.parse.urlencode(params), headers=UA)
    return json.loads(urllib.request.urlopen(req, timeout=30).read()).get("results", [])


def save(r, folder):
    os.makedirs(folder, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", (r.get("title") or "track").lower()).strip("-")[:40] or "track"
    ext = (r.get("filetype") or "mp3").replace("mp32", "mp3")
    path = os.path.join(folder, f"{slug}-{r['id'][:6]}.{ext}")
    if not os.path.exists(path):
        req = urllib.request.Request(r["url"], headers=UA)
        with urllib.request.urlopen(req, timeout=120) as resp, open(path, "wb") as out:
            shutil.copyfileobj(resp, out)
    meta = {"title": r.get("title"), "creator": r.get("creator"), "license": r.get("license"),
            "license_url": r.get("license_url"), "source": r.get("foreign_landing_url"), "provider": r.get("source"),
            "seconds": round((r.get("duration") or 0) / 1000)}
    json.dump(meta, open(path + ".json", "w"), indent=1)
    return path, meta


def music(mood, lo=30, hi=300, allow_by=False):
    folder = os.path.join(LIB, "Music")
    tried = [(f"{mood} music", "cc0,pdm", None), (mood, "cc0,pdm", None), (f"{mood} loop", "cc0,pdm", None)]
    if allow_by:
        tried.append((mood, "by", "music"))
    for q, lic, cat in tried:
        rs = [r for r in search(q, lic, cat) if lo * 1000 <= (r.get("duration") or 0) <= hi * 1000 and r.get("url")]
        if rs:
            path, meta = save(rs[0], folder)
            print(path)
            if meta["license"] not in ("cc0", "pdm"):
                print(f"CREDIT: Music: \"{meta['title']}\" by {meta['creator']} ({meta['license'].upper()}) {meta['source']}")
            return path
    sys.exit(f"no {mood} track between {lo}-{hi}s")


def sfx(name):
    if os.path.isdir(BUNDLED):
        for f in sorted(os.listdir(BUNDLED)):
            if f.endswith(".mp3") and name.lower() in f.lower():
                print(os.path.join(BUNDLED, f))
                return
    rs = [r for r in search(name, "cc0", "sound_effect") if (r.get("duration") or 0) <= 8000 and r.get("url")]
    if not rs:
        sys.exit(f"no {name} sound")
    print(save(rs[0], os.path.join(LIB, "SFX"))[0])


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "music":
        lo = int(a[a.index("--min") + 1]) if "--min" in a else 30
        hi = int(a[a.index("--max") + 1]) if "--max" in a else 300
        music(a[1], lo, hi, "--allow-by" in a)
    elif a[0] == "sfx":
        sfx(a[1])
