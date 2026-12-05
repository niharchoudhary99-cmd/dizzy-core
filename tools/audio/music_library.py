"""Dizzy's background-music library: Nihar's Google Drive folder Dizzy › 05 Brand Kit › Music.

Anything in that folder (and its subfolders) is BGM Dizzy can use. Drop a track in Dizzy › 00 Drop Here and Dizzy files
it there. Each track is listened to once (earshot, on the Mac) and tagged with a score for each of the 12 moods,
vocals, energy, tempo, where the intro has built up, and how close it is to Nihar's taste (his editor's tracks).
Tags live in state/music_catalog.json (in the repo, so cloud runs pick without listening).

  python3 -I tools/audio/music_library.py sync [--commit]           # Mac (hourly via mac-sync): new/changed tracks -> tags
  python3 -I tools/audio/music_library.py pick <mood> --len <s> [--energy low|mid|high] [--vocals] [--n 3]
                                                                    # best usable track(s): downloads it, prints path + bgm_in
  python3 -I tools/audio/music_library.py used <drive id> "<label>" # record a use (rotation: no repeat within 7 days)
  python3 -I tools/audio/music_library.py list [<mood>]             # what's in the library
  python3 -I tools/audio/music_library.py seed                      # Mac, once: free tracks into Drive (see seed())

Usable = any subfolder except ones whose name says "Epidemic" (licensed to whoever holds that subscription, not to
Nihar's channels) unless state/music_policy.json says {"epidemic_ok": true} (set it only once Nihar has his own
Epidemic subscription with his channels connected). Moods: see tools/audio/epidemic.py MOODS.
"""
import contextlib, io, json, mimetypes, os, re, subprocess, sys, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import drive  # noqa: E402
from epidemic import MOODS  # noqa: E402

CAT = os.path.join(ROOT, "state", "music_catalog.json")
USES = os.path.join(ROOT, "state", "music_uses.json")
TASTE = os.path.join(ROOT, "state", "music_taste.json")
POLICY = os.path.join(ROOT, "state", "music_policy.json")
TREE = os.path.join(ROOT, "state", "dizzy_tree.json")
LOCAL = os.path.expanduser("~/Movies/DE Library/Music/library")
EPY = os.path.expanduser("~/.venvs/earshot/bin/python")
AUDIO = ("audio/",)
EXT = (".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg")
VOCAL_P = 0.08  # AudioSet singing/rapping prob above this = a song with a singer (Conte de Fées songs 0.13-0.21, instrumentals <= 0.03)


def music_folder():
    return json.load(open(TREE))["05 Brand Kit/Music"]


def walk(fid, tok, path=""):
    page = None
    while True:
        q = urllib.parse.urlencode({"q": f"'{fid}' in parents and trashed=false",
                                    "fields": "nextPageToken,files(id,name,mimeType,size,md5Checksum,modifiedTime,description)",
                                    "pageSize": 1000, "supportsAllDrives": "true", "includeItemsFromAllDrives": "true",
                                    **({"pageToken": page} if page else {})})
        d = drive._get(f"{drive.API}/files?{q}", tok)
        for f in d.get("files", []):
            if f["mimeType"] == "application/vnd.google-apps.folder":
                yield from walk(f["id"], tok, f"{path}/{f['name']}".lstrip("/"))
            elif (f["mimeType"].startswith(AUDIO) or f["name"].lower().endswith(EXT)) and not f["name"].startswith("._"):
                f["folder"] = path
                yield f
        page = d.get("nextPageToken")
        if not page:
            break


def local_path(item):
    return os.path.join(LOCAL, f"{item['id'][:10]}-{re.sub(r'[^A-Za-z0-9._-]+', '_', item['name'])[:80]}")


def fetch(item):
    p = local_path(item)
    if not os.path.exists(p):
        os.makedirs(LOCAL, exist_ok=True)
        with contextlib.redirect_stdout(io.StringIO()):
            drive.get(item["id"], p + ".part")
        os.rename(p + ".part", p)
    return p


def policy():
    return json.load(open(POLICY)) if os.path.exists(POLICY) else {"epidemic_ok": False}


def usable(item, pol=None):
    pol = pol or policy()
    if item["id"] in pol.get("off", {}):
        return False
    if item["id"] in pol.get("on", {}):   # cleared by Nihar (e.g. his editor's Epidemic plan covers his channels)
        return True
    return pol.get("epidemic_ok") or "epidemic" not in (item.get("folder", "") + " " + item["name"][:3]).lower() \
        and not item["name"].startswith("ES_")


def sync():
    tok = drive.access_token()
    old = {x["id"]: x for x in json.load(open(CAT))} if os.path.exists(CAT) else {}
    items, todo = [], []
    for f in walk(music_folder(), tok):
        it = {"id": f["id"], "name": f["name"], "folder": f["folder"], "md5": f.get("md5Checksum"),
              "license": (f.get("description") or "").strip()[:200]}
        prev = old.get(f["id"])
        if prev and prev.get("md5") == it["md5"] and prev.get("moods"):
            it = {**prev, **it}
        else:
            todo.append(it)
        items.append(it)
    if todo:
        if not os.path.exists(EPY):
            sys.exit(f"{len(todo)} new tracks need tags, but earshot isn't installed here (tagging runs on the Mac)")
        paths = {fetch(it): it for it in todo}
        out = os.path.join(LOCAL, "_tags.json")
        for i in range(0, len(paths), 40):   # batches: one model load per 40 tracks
            batch = list(paths)[i:i + 40]
            subprocess.run([EPY, "-I", os.path.join(HERE, "music_tag.py"), out, *batch, "--taste", TASTE], check=True,
                           stdout=subprocess.DEVNULL)
            for p, t in json.load(open(out)).items():
                paths[p].update(t)
    items.sort(key=lambda x: (x["folder"], x["name"]))
    json.dump(items, open(CAT, "w"), indent=1, ensure_ascii=False)
    pol = policy()
    n_ok = sum(usable(x, pol) for x in items)
    print(f"music library: {len(items)} tracks ({n_ok} usable, {len(todo)} newly tagged) -> {CAT}")
    return todo


def _api(**kw):
    import de  # noqa: E402  (Dizzy's API client; works on the Mac and in cloud runs)
    return de.api(**kw)


def uses():
    """Recent uses live in Dizzy's database (cloud runs don't commit to the repo); a local file is the fallback."""
    try:
        return _api(action="state-get", k="music_uses").get("v") or []
    except Exception:
        return json.load(open(USES)) if os.path.exists(USES) else []


def rank(mood, length=None, energy=None, vocals=False):
    if mood not in MOODS:
        sys.exit(f"unknown mood {mood!r}; moods: {', '.join(MOODS)}")
    cat, pol = json.load(open(CAT)), policy()
    recent = {u["id"] for u in uses()
              if datetime.fromisoformat(u["at"]) > datetime.now(timezone.utc) - timedelta(days=7)}
    out = []
    for it in cat:
        if not it.get("moods") or not usable(it, pol) or it["id"] in recent:
            continue
        if not vocals and it.get("vocals_p", 0) > VOCAL_P:
            continue
        zs = list(it["moods"].values())
        # fit = how well it matches this mood, plus how much MORE it fits this mood than its own average (so one
        # strong all-rounder doesn't top every mood), plus a smaller pull toward his taste (~0.6 unlike, ~0.9 his editor's)
        s = it["moods"][mood] + 0.8 * (it["moods"][mood] - sum(zs) / len(zs)) + 4 * ((it.get("taste") or 0.6) - 0.6)
        if energy:
            e = it.get("energy_z", 1.5)
            s -= abs(e - {"low": 0.8, "mid": 1.7, "high": 2.6}[energy])
        if length and it.get("seconds") and it["seconds"] - it.get("intro_end", 0) < length:
            s -= 1.0   # too short to cover the reel from its built-up section: still usable (editor loops/fades)
        out.append((round(s, 2), it))
    return sorted(out, key=lambda x: -x[0])


def pick(mood, length=None, energy=None, vocals=False, n=1):
    r = rank(mood, length, energy, vocals)
    if not r:
        sys.exit(f"no usable track for {mood}; fall back to: python3 -I audio_fetch.py music \"<mood words>\"")
    for s, it in r[:n]:
        p = fetch(it)
        print(json.dumps({"path": p, "id": it["id"], "name": it["name"], "score": s, "bpm": it.get("bpm"),
                          "seconds": it.get("seconds"), "bgm_in": it.get("intro_end", 0), "license": it.get("license")},
                         ensure_ascii=False))


def used(fid, label):
    u = uses()
    u.append({"id": fid, "label": label, "at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    u = u[-300:]
    try:
        _api(action="state-set", k="music_uses", v=u)
    except Exception:
        json.dump(u, open(USES, "w"), indent=1)
    print("noted")


# ---------- seeding (Mac, once) ----------
def upload(path, parent, tok, description=""):
    meta = {"name": os.path.basename(path), "parents": [parent], "description": description}
    boundary = "dizzy" + str(int(time.time() * 1000))
    ctype = mimetypes.guess_type(path)[0] or "audio/mpeg"
    body = (f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{json.dumps(meta)}\r\n"
            f"--{boundary}\r\nContent-Type: {ctype}\r\n\r\n").encode() + open(path, "rb").read() + f"\r\n--{boundary}--".encode()
    req = urllib.request.Request("https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart&supportsAllDrives=true",
                                 body, {"Authorization": f"Bearer {tok}", "Content-Type": f"multipart/related; boundary={boundary}"})
    return json.loads(urllib.request.urlopen(req, timeout=600).read())["id"]


def subfolder(name, tok):
    sys.path.insert(0, ROOT)
    import drive_org  # noqa: E402
    return drive_org.folder(name, music_folder(), tok)


def tag_files(paths):
    """Tags for these files; already-tagged ones are reused (the seed can be re-run after a network blip)."""
    cache = os.path.join(LOCAL, "_seedtags_all.json")
    res = json.load(open(cache)) if os.path.exists(cache) else {}
    todo = [p for p in paths if p not in res]
    out = os.path.join(LOCAL, "_seedtags.json")
    for i in range(0, len(todo), 40):
        subprocess.run([EPY, "-I", os.path.join(HERE, "music_tag.py"), out, *todo[i:i + 40], "--taste", TASTE],
                       check=True, stdout=subprocess.DEVNULL)
        res.update(json.load(open(out)))
        json.dump(res, open(cache, "w"))
    return {p: res[p] for p in paths if p in res}


def best_for_business(tags, keep):
    """Keep tracks that sound like his taste and fit at least one business mood, instrumental only."""
    biz = ["confident-driving", "warm-inspiring", "focused-minimal", "curious-mystery", "dark-tension",
           "epic-triumphant", "emotional-story", "lofi-chill", "upbeat-positive", "calm-reflective"]
    scored = []
    for p, t in tags.items():
        if t["vocals_p"] > VOCAL_P or t["seconds"] < 45:
            continue
        fit = max(t["moods"][m] for m in biz)
        scored.append((fit + 10 * ((t.get("taste") or 0.6) - 0.6), p))
    scored.sort(reverse=True)
    # spread across moods: at most keep//4 per top mood
    per, out = {}, []
    for s, p in scored:
        top = max(tags[p]["moods"], key=tags[p]["moods"].get)
        if per.get(top, 0) < max(3, keep // 4):
            per[top] = per.get(top, 0) + 1
            out.append(p)
        if len(out) >= keep:
            break
    return out


def seed(keep_cdf=30, keep_cc0=25):
    """Conte de Fées (free, commercial OK, no credit, not in Content ID; https://conte-de-fees.com/how-to-use) and
    Openverse CC0 music, ranked by mood fit + Nihar's taste, uploaded to Music/Free · <source>."""
    tok = drive.access_token()
    stage = os.path.join(LOCAL, "_seed")
    os.makedirs(stage, exist_ok=True)
    ua = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) dizzy-music-library"}
    # 1. Conte de Fées: their own track list; BGM only (no vocal songs)
    tracks = json.loads(urllib.request.urlopen(urllib.request.Request("https://conte-de-fees.com/data/tracks.json", headers=ua), timeout=60).read())
    cdf = {}
    for t in tracks:
        if t.get("type") != "BGM" or not str(t.get("filePath", "")).startswith("https://conte-de-fees.com/"):
            continue
        p = os.path.join(stage, f"cdf-{t['id']:04d}-{re.sub(r'[^A-Za-z0-9]+', '-', t.get('titleEn') or 'track')[:40]}.mp3")
        if not os.path.exists(p):
            try:
                with urllib.request.urlopen(urllib.request.Request(t["filePath"], headers=ua), timeout=120) as r:  # their server refuses Python's default agent
                    data = r.read()
                open(p, "wb").write(data)
            except Exception as e:
                print(f"  skip {t['id']} ({e})", file=sys.stderr)
                continue
            time.sleep(0.5)  # polite, sequential
        cdf[p] = t
    # 2. Openverse CC0 music, searched in his editor's direction
    api = "https://api.openverse.org/v1/audio/"
    cc0 = {}
    for q in ["hip hop beat", "lofi", "trap beat", "chill beat", "corporate", "motivational", "inspiring", "cinematic",
              "upbeat", "groove", "piano", "ambient"]:
        for page in (1, 2):
            if len(cc0) >= 90:
                break
            qs = urllib.parse.urlencode({"q": q, "license": "cc0,pdm", "page_size": 20, "page": page})
            try:
                res = json.loads(urllib.request.urlopen(urllib.request.Request(api + "?" + qs, headers=ua), timeout=30).read())["results"]
            except Exception:
                break
            for r in res:
                if len(cc0) >= 90:   # plenty to rank 25 from; these hosts are slow (~2 files a minute)
                    break
                if (r.get("filetype") or "mp3").lower() not in ("mp3", "mp32", "wav", "ogg", "flac", "m4a"):
                    continue   # MIDI etc.: notes, not audio
                if not 60000 <= (r.get("duration") or 0) <= 320000 or r["id"] in {x["id"] for x in cc0.values()}:
                    continue
                p = os.path.join(stage, f"cc0-{r['id'][:8]}-{re.sub(r'[^A-Za-z0-9]+', '-', r.get('title') or 'track')[:40]}.{(r.get('filetype') or 'mp3').replace('mp32', 'mp3')}")
                if not os.path.exists(p):
                    try:
                        with urllib.request.urlopen(urllib.request.Request(r["url"], headers=ua), timeout=120) as resp, open(p, "wb") as f:
                            f.write(resp.read())
                    except Exception:
                        continue
                cc0[p] = r
            time.sleep(0.7)
    print(f"candidates: {len(cdf)} Conte de Fées, {len(cc0)} CC0; tagging...")
    tags = tag_files(list(cdf) + list(cc0))
    for src, cands, keep, folder, lic in (
            ("cdf", cdf, keep_cdf, "Free · Conte de Fées",
             lambda t: f"Conte de Fées (HiLi), free incl. commercial, no credit needed, not in Content ID. https://conte-de-fees.com/how-to-use"),
            ("cc0", cc0, keep_cc0, "Free · CC0",
             lambda r: f"{r.get('license','cc0').upper()} via Openverse ({r.get('source')}): {r.get('title')} by {r.get('creator')}. {r.get('foreign_landing_url')}")):
        chosen = best_for_business({p: tags[p] for p in cands if p in tags}, keep)
        fid = subfolder(folder, tok)
        have = {f["name"] for f in walk(fid, tok)}
        for p in chosen:
            if os.path.basename(p) not in have:
                upload(p, fid, tok, lic(cands[p]))
        print(f"{folder}: uploaded {len(chosen)} of {len(cands)}")


if __name__ == "__main__":
    a = sys.argv[1:]
    cmd = a[0] if a else ""
    flag = lambda n, d=None, c=str: c(a[a.index(n) + 1]) if n in a else d
    if cmd == "sync":
        sync()
        if "--commit" in a:   # mac-sync: share the tags with cloud runs
            subprocess.run(["git", "-C", ROOT, "add", "state/music_catalog.json", "state/music_taste.json"], check=True)
            if subprocess.run(["git", "-C", ROOT, "diff", "--cached", "--quiet"]).returncode:
                subprocess.run(["git", "-C", ROOT, "commit", "-q", "-m", "Music library: tags updated"], check=True)
    elif cmd == "pick":
        pick(a[1], flag("--len", None, float), flag("--energy"), "--vocals" in a, flag("--n", 1, int))
    elif cmd == "used":
        used(a[1], a[2] if len(a) > 2 else "")
    elif cmd == "list":
        cat, pol = json.load(open(CAT)), policy()
        mood = a[1] if len(a) > 1 else None
        rows = rank(mood) if mood else [(0, x) for x in cat]
        for s, it in rows:
            top = max(it["moods"], key=it["moods"].get) if it.get("moods") else "-"
            print(f"{'ok ' if usable(it, pol) else 'OFF'} {s:5} {top:18} {it.get('bpm', '-'):>4} bpm  {it['folder'][:22]:22} {it['name'][:50]}")
    elif cmd == "seed":
        seed()
    else:
        sys.exit(__doc__)
