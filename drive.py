"""Google Drive (read-only) for the evergreen media library — official Drive API, stdlib only.

  python3 drive.py auth                 one-time consent in the browser (read-only access)
  python3 drive.py list <folder_id>     list media in a folder tree (prints JSON lines)
  python3 drive.py catalog              refresh ~/Movies/DE Library/catalog.json from the library folders
  python3 drive.py get <file_id> <dest> download one file (used by the editor, on demand)
  python3 drive.py inbox-setup          create "DE Inbox" (+ "Processed") in My Drive, save ids to config.json
  python3 drive.py inbox-pull <dir>     download new files from DE Inbox (not Processed) into <dir>
  python3 drive.py inbox-done <name>    move a raw file (by file name) from DE Inbox to DE Inbox/Processed
  python3 drive.py inbox-cleanup [days] trash Processed files older than N days (default 14) whose drafts are all done

Uses the same Google OAuth client as the YouTube tools (~/.youtube-mcp/client_secret.json)
with its own token file (~/.config/distribution-engine/google_drive_token.json).
"""
import http.server, json, os, sys, threading, time, urllib.parse, urllib.request, webbrowser

CLIENT = json.load(open(os.path.expanduser("~/.youtube-mcp/client_secret.json")))["installed"]
TOKEN_FILE = os.path.expanduser("~/.config/distribution-engine/google_drive_token.json")
SCOPE = "https://www.googleapis.com/auth/drive"  # read + write: library reads, DE Inbox moves/trash (re-consented 2026-11)
LIBRARY = os.path.expanduser("~/Movies/DE Library")
CATALOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "library", "catalog.json")  # lives in the repo (shared by Mac + cloud)
SOURCES = {  # what the library catalog indexes (restructured into Nihar's Dizzy tree, 2026-11-28)
    # "RAW- Nihar" (old editor folder 1FlWoguQ6wvg5f229I9GaUWsP9mBn_zgL) retired 2026-11-28: his files moved into Dizzy,
    # editor-owned ones copied; only the editor's originals remain there.
    "proof": "1Xz1uB-sjStPVvQA04tHJW5M6k4yrMg3X",   # prospect-facing "P&S | Client Reviews" (read only, never reorganised)
}


def sources():
    """SOURCES plus the Dizzy tree folders that hold media (filled in by drive_org.py tree)."""
    s = dict(SOURCES)
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # -I runs don't put the script dir on the path
        import drive_org  # noqa: E402
        t = drive_org.load()
        s.update({"dizzy_broll": t["02 B-roll Library"], "dizzy_proof": t["03 Proof"], "photo": t[__import__("dizzy_profile").PHOTOS_FOLDER],
                  "projects": t["01 Projects"], "archive_raw": t["08 Archive/Old Talking-head Raw"], "ad_shoots": t["08 Archive/Ad Shoots"],
                  "references": t["06 References"]})
    except Exception:  # noqa: BLE001
        pass
    return s
API = "https://www.googleapis.com/drive/v3"


def auth():
    port = 8765
    redirect = f"http://localhost:{port}"
    code = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            code["c"] = (q.get("code") or [None])[0]
            self.send_response(200); self.end_headers()
            self.wfile.write(b"Drive access granted. You can close this tab.")
        def log_message(self, *a): pass

    srv = http.server.HTTPServer(("localhost", port), H)
    threading.Thread(target=srv.handle_request, daemon=True).start()
    url = CLIENT["auth_uri"] + "?" + urllib.parse.urlencode({
        "client_id": CLIENT["client_id"], "redirect_uri": redirect, "response_type": "code",
        "scope": SCOPE, "access_type": "offline", "prompt": "consent"})
    print("Opening Google consent (Drive read + write)…")
    webbrowser.open(url)
    for _ in range(300):
        if code.get("c"):
            break
        time.sleep(1)
    if not code.get("c"):
        sys.exit("no consent received")
    body = urllib.parse.urlencode({"code": code["c"], "client_id": CLIENT["client_id"],
                                   "client_secret": CLIENT["client_secret"], "redirect_uri": redirect,
                                   "grant_type": "authorization_code"}).encode()
    tok = json.loads(urllib.request.urlopen(CLIENT["token_uri"], data=body).read())
    os.makedirs(os.path.dirname(TOKEN_FILE), exist_ok=True)
    json.dump({"refresh_token": tok["refresh_token"]}, open(TOKEN_FILE, "w"))
    os.chmod(TOKEN_FILE, 0o600)
    print("saved Drive access (read + write)")


def access_token():
    rt = json.load(open(TOKEN_FILE))["refresh_token"]
    body = urllib.parse.urlencode({"client_id": CLIENT["client_id"], "client_secret": CLIENT["client_secret"],
                                   "refresh_token": rt, "grant_type": "refresh_token"}).encode()
    return json.loads(urllib.request.urlopen(CLIENT["token_uri"], data=body).read())["access_token"]


def _get(url, tok):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {tok}"})
    return json.loads(urllib.request.urlopen(req, timeout=60).read())


FIELDS = ("nextPageToken,files(id,name,mimeType,size,modifiedTime,parents,thumbnailLink,"
          "videoMediaMetadata(width,height,durationMillis),imageMediaMetadata(width,height))")


def walk(folder_id, tok, path=""):
    page = None
    while True:
        q = urllib.parse.urlencode({"q": f"'{folder_id}' in parents and trashed=false", "fields": FIELDS,
                                    "pageSize": 1000, "supportsAllDrives": "true",
                                    "includeItemsFromAllDrives": "true", **({"pageToken": page} if page else {})})
        d = _get(f"{API}/files?{q}", tok)
        for f in d.get("files", []):
            if f["mimeType"] == "application/vnd.google-apps.folder":
                yield from walk(f["id"], tok, f"{path}/{f['name']}")
            elif f["mimeType"].startswith(("video/", "image/")):
                f["folder"] = path
                yield f
        page = d.get("nextPageToken")
        if not page:
            break


def catalog():
    """Refresh the catalog, keeping tags already written for files that haven't changed."""
    tok = access_token()
    os.makedirs(LIBRARY, exist_ok=True)
    path = CATALOG
    old = {x["id"]: x for x in json.load(open(path))} if os.path.exists(path) else {}
    out = []
    for source, fid in sources().items():
        for f in walk(fid, tok):
            v, im = f.get("videoMediaMetadata") or {}, f.get("imageMediaMetadata") or {}
            w, h = v.get("width") or im.get("width"), v.get("height") or im.get("height")
            item = {"id": f["id"], "name": f["name"], "source": source, "folder": f["folder"],
                    "type": "video" if f["mimeType"].startswith("video/") else "image",
                    "width": w, "height": h,
                    "orientation": None if not (w and h) else "vertical" if h > w else "horizontal" if w > h else "square",
                    "seconds": round(int(v["durationMillis"]) / 1000, 1) if v.get("durationMillis") else None,
                    "size_mb": round(int(f.get("size", 0)) / 1048576, 1), "modified": f.get("modifiedTime")}
            prev = old.get(f["id"])
            if prev and (prev.get("modified") == item["modified"] or prev.get("size_mb") == item["size_mb"]):  # renames/moves change modifiedTime, not content
                # keep every label written for this file (tags, mood, ideas, segments, proof fields, rejects...)
                item = {**{k: v for k, v in prev.items() if k not in item}, **item}
            elif prev and prev.get("rejected_for"):
                item["rejected_for"] = prev["rejected_for"]
            if any(o_["id"] == item["id"] for o_ in out):
                continue
            out.append(item)
    json.dump(out, open(path, "w"), indent=1)
    untagged = sum(1 for x in out if not x.get("tags"))
    print(f"catalog: {len(out)} files ({untagged} still need tags) -> {path}")


def get(file_id, dest):
    tok = access_token()
    req = urllib.request.Request(f"{API}/files/{file_id}?alt=media&supportsAllDrives=true",
                                 headers={"Authorization": f"Bearer {tok}"})
    with urllib.request.urlopen(req, timeout=1800) as r, open(dest, "wb") as out:
        while chunk := r.read(1 << 20):
            out.write(chunk)
    print(dest)


CFG = os.path.expanduser("~/.config/distribution-engine/config.json")


def _req(method, url, tok, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Authorization": f"Bearer {tok}",
                                 **({"Content-Type": "application/json"} if data else {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}


def _cfg():
    return json.load(open(CFG)) if os.path.exists(CFG) else {}


def inbox_setup():
    tok, cfg = access_token(), _cfg()
    if cfg.get("drive_inbox") and cfg.get("drive_processed"):
        print("already set up:", cfg["drive_inbox"]); return
    folder = "application/vnd.google-apps.folder"
    inbox = _req("POST", f"{API}/files?fields=id", tok, {"name": "DE Inbox", "mimeType": folder})["id"]
    done = _req("POST", f"{API}/files?fields=id", tok, {"name": "Processed", "mimeType": folder, "parents": [inbox]})["id"]
    cfg.update(drive_inbox=inbox, drive_processed=done)
    json.dump(cfg, open(CFG, "w"), indent=1)
    print("created DE Inbox", inbox, "and Processed", done)


def inbox_list(tok=None, folder=None, folders=False):
    tok, cfg = tok or access_token(), _cfg()
    kind = "" if folders else " and mimeType != 'application/vnd.google-apps.folder'"
    q = urllib.parse.urlencode({"q": f"'{folder or cfg['drive_inbox']}' in parents and trashed=false{kind}",
                                "fields": "files(id,name,size,mimeType,createdTime,modifiedTime)", "pageSize": 200})
    return _get(f"{API}/files?{q}", tok).get("files", [])


DROP_MAP = "drop_map.json"  # in the local dump dir: local path -> Drive id + which dropped item it belongs to


def inbox_pull(dest):
    """Download everything waiting in Dizzy/00 Drop Here: videos, audio, images, and whole dropped folders (a dropped
    folder = one video with its own assets). Skips files already downloaded. Prints the local paths."""
    tok = access_token()
    os.makedirs(dest, exist_ok=True)
    mp_path = os.path.join(dest, DROP_MAP)
    mp = json.load(open(mp_path)) if os.path.exists(mp_path) else {}

    def pull(folder, local_dir, top):
        for f in inbox_list(tok, folder, folders=True):
            if f["name"].startswith("_"):  # e.g. "_Waiting for Nihar": parked items, not new work
                continue
            if f["mimeType"] == "application/vnd.google-apps.folder":
                sub = os.path.join(local_dir, f["name"])
                os.makedirs(sub, exist_ok=True)
                pull(f["id"], sub, top or {"id": f["id"], "name": f["name"]})
                continue
            # 2026-12-02 audit: only video/audio/image used to come down, but the dispatcher counts EVERY item in the
            # folder, so a typed brief (.txt), a PDF or a Google Doc fired a run every hour that could never see it.
            # Now everything arrives: Google files are exported to text/csv, anything else unexportable becomes a
            # small .drive-item.txt stub so the run can file it or park it in _Waiting for Nihar.
            mt = f["mimeType"]
            export = {"application/vnd.google-apps.document": ("text/plain", ".txt"),
                      "application/vnd.google-apps.presentation": ("text/plain", ".txt"),
                      "application/vnd.google-apps.spreadsheet": ("text/csv", ".csv")}.get(mt)
            out = os.path.join(local_dir, f["name"] + (export[1] if export else ".drive-item.txt" if mt.startswith("application/vnd.google-apps.") else ""))
            mp[out] = {"id": f["id"], "top": (top or {}).get("id") or f["id"], "top_name": (top or {}).get("name"),
                       "mime": mt}
            if mt.startswith("application/vnd.google-apps.") and not export:
                if not os.path.exists(out):
                    open(out, "w").write(f"Google Drive item that can't be downloaded as a file: {f['name']} ({mt}, id {f['id']}).\n"
                                         "File it with drive_org.py (it moves the Drive item by id) or park it with `hold`.\n")
                    print(out)
                continue
            if os.path.exists(out) and (export or os.path.getsize(out) == int(f.get("size") or 0)):
                continue
            url = (f"{API}/files/{f['id']}/export?" + urllib.parse.urlencode({"mimeType": export[0]})) if export else f"{API}/files/{f['id']}?alt=media"
            req = urllib.request.Request(url, headers={"Authorization": f"Bearer {tok}"})
            with urllib.request.urlopen(req, timeout=3600) as r, open(out + ".part", "wb") as o:
                while chunk := r.read(1 << 20):
                    o.write(chunk)
            os.replace(out + ".part", out)
            old = time.time() - 600
            os.utime(out, (old, old))  # past the worker's "still copying" guard
            print(out)

    pull(_cfg()["drive_inbox"], dest, None)
    json.dump(mp, open(mp_path, "w"), indent=1)


def inbox_done(name):
    """Old name kept for compatibility: file a processed raw take into 01 Projects (topic = file name)."""
    import drive_org  # noqa: E402
    drive_org.file_item(name, "project", os.path.splitext(os.path.basename(name))[0])


def inbox_cleanup(days=14):
    """Retired 2026-11-28: raw files are kept, filed under Dizzy/01 Projects (Nihar's restructure)."""
    return []


def thumb(file_id, dest):
    """Drive's own thumbnail (small JPEG) — enough to tag a clip without downloading it."""
    tok = access_token()
    f = _get(f"{API}/files/{file_id}?fields=thumbnailLink&supportsAllDrives=true", tok)
    link = (f.get("thumbnailLink") or "").replace("=s220", "=s640")
    if not link:
        return None
    req = urllib.request.Request(link, headers={"Authorization": f"Bearer {tok}"})
    open(dest, "wb").write(urllib.request.urlopen(req, timeout=60).read())
    return dest


def thumbs(n, out_dir):
    """Thumbnails of the next n untagged files + manifest.json, for the tagging job."""
    path = CATALOG
    cat = json.load(open(path))
    todo = [x for x in cat if not x.get("tags")][:n]
    os.makedirs(out_dir, exist_ok=True)
    man = []
    for x in todo:
        dest = os.path.join(out_dir, f"{x['id']}.jpg")
        try:
            if thumb(x["id"], dest):
                man.append({k: x.get(k) for k in ("id", "name", "source", "folder", "type", "orientation", "seconds")} | {"thumb": dest})
        except Exception as e:  # noqa: BLE001 — one bad file shouldn't stop the batch
            man.append({"id": x["id"], "name": x["name"], "error": str(e)[:100]})
    json.dump(man, open(os.path.join(out_dir, "manifest.json"), "w"), indent=1)
    print(f"{len(man)} thumbnails -> {out_dir}  ({sum(1 for x in cat if not x.get('tags')) - len(man)} more after this)")


def set_tags(tags_file):
    """Merge tagger output (see tag_prompt.md) into the catalog."""
    path = CATALOG
    cat = json.load(open(path))
    new = {t["id"]: t for t in json.load(open(tags_file))}
    for x in cat:
        t = new.get(x["id"])
        if t:  # every field the tagger wrote (kind, tags, mood, ideas, segments, avoid, quality, category, name...)
            x.update({k: v for k, v in t.items() if k not in ("id", "name")})
            if t.get("name"):
                x["label_name"] = t["name"]  # proposed tidy file name (the Drive rename happens when filing)
            x["tags"] = t.get("tags") or ["untaggable"]
            if x.get("kind") == "talking_head":
                x["usable_as_broll"] = False
    json.dump(cat, open(path, "w"), indent=1)
    print(f"tagged {len(new)}; {sum(1 for x in cat if not x.get('tags'))} left")


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "auth": auth()
    elif cmd == "list":
        for f in walk(sys.argv[2], access_token()):
            print(json.dumps({k: f.get(k) for k in ("id", "name", "mimeType", "folder", "size")}))
    elif cmd == "catalog": catalog()
    elif cmd == "get": get(sys.argv[2], sys.argv[3])
    elif cmd == "thumb": print(thumb(sys.argv[2], sys.argv[3]))
    elif cmd == "thumbs": thumbs(int(sys.argv[2]), sys.argv[3])
    elif cmd == "set-tags": set_tags(sys.argv[2])
    elif cmd == "inbox-setup": inbox_setup()
    elif cmd == "inbox-pull": inbox_pull(sys.argv[2])
    elif cmd == "inbox-done": inbox_done(sys.argv[2])
    elif cmd == "inbox-cleanup": inbox_cleanup(int(sys.argv[2]) if len(sys.argv) > 2 else 14)
