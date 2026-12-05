"""Nihar's "Dizzy" Drive tree: create it, file things into it, and keep it tidy (official Drive API).

  python3 -I drive_org.py tree                 create/find every folder, save ids to state/dizzy_tree.json
  python3 -I drive_org.py show                 print the tree ids
  python3 -I drive_org.py file <dropped file> <project|broll|proof|photo|brandkit|reference|archive|hold> "<topic or category>"
                                [--name "<new name.ext>"] [--tags '<catalog json>']   file one item from 00 Drop Here

Layout (2026-11-28, Nihar's go-ahead):
  Dizzy/00 Drop Here            anything new: raw takes, voice notes, B-roll, screenshots, photos (Dizzy sorts it)
  Dizzy/01 Projects/YYYY-MM/<date> <topic>/   one folder per piece: raw + its own assets
  Dizzy/02 B-roll Library/<category>/
  Dizzy/03 Proof/<category>/    internal proof library (shortcuts to the prospect folder + new proofs)
  Dizzy/04 Photos of Nihar/<category>/
  Dizzy/05 Brand Kit/<kind>/
  Dizzy/06 References/          reels whose style he likes
  Dizzy/07 Published/YYYY-MM/   final exports
  Dizzy/08 Archive/<kind>/
The prospect-facing proof folder "P&S | Client Reviews" is never renamed or reordered (his manual 00./0./1. order).
"""
import json, os, sys, urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drive  # noqa: E402
from dizzy_profile import PHOTOS_FOLDER, WAITING_FOLDER  # noqa: E402

TREE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state", "dizzy_tree.json")  # folder ids (not secret): shared with the cloud via the repo
FOLDER = "application/vnd.google-apps.folder"
BROLL_CATS = ["Work & Laptop", "Cafe & Lifestyle", "Travel & Outdoors", "City & Night", "Calls & Team",
              "Events & Stage", "Gym & Health", "Home", "Screen Recordings", "Other"]
PROOF_CATS = ["Revenue & Payments", "Client Results", "Testimonial Videos", "Call Bookings",
              "Ads Results", "Reviews & Praise"]
PHOTO_CATS = ["Portraits", "Lifestyle", "Events & Stage", "AI-generated"]
BRAND_CATS = ["Fonts", "Music", "Sound Effects", "Overlays", "Motion Backgrounds", "Memes", "Templates & Bonuses"]
ARCHIVE_CATS = ["Old Talking-head Raw", "Old Edits (editor 2025)", "Ad Shoots"]
LAYOUT = {
    "00 Drop Here": [], "01 Projects": [], "02 B-roll Library": BROLL_CATS, "03 Proof": PROOF_CATS,
    PHOTOS_FOLDER: PHOTO_CATS, "05 Brand Kit": BRAND_CATS, "06 References": [], "07 Published": [],
    "08 Archive": ARCHIVE_CATS,
}


def _tok():
    return drive.access_token()


def find(name, parent, tok, mime=FOLDER):
    q = f"name = '{name.replace(chr(39), chr(92) + chr(39))}' and '{parent}' in parents and trashed = false and mimeType = '{mime}'"
    d = drive._get(f"{drive.API}/files?" + urllib.parse.urlencode({"q": q, "fields": "files(id,name)",
                   "supportsAllDrives": "true", "includeItemsFromAllDrives": "true"}), tok)
    f = d.get("files", [])
    return f[0]["id"] if f else None


def folder(name, parent, tok):
    fid = find(name, parent, tok)
    if fid:
        return fid
    return drive._req("POST", f"{drive.API}/files?supportsAllDrives=true&fields=id", tok,
                      {"name": name, "mimeType": FOLDER, "parents": [parent]})["id"]


def move(fid, new_parent, tok, name=None):
    meta = drive._get(f"{drive.API}/files/{fid}?fields=parents&supportsAllDrives=true", tok)
    q = urllib.parse.urlencode({"addParents": new_parent, "removeParents": ",".join(meta.get("parents", [])),
                                "supportsAllDrives": "true", "fields": "id,name,parents"})
    return drive._req("PATCH", f"{drive.API}/files/{fid}?{q}", tok, {"name": name} if name else {})


def rename(fid, name, tok):
    return drive._req("PATCH", f"{drive.API}/files/{fid}?supportsAllDrives=true&fields=id,name", tok, {"name": name})


def copy(fid, parent, tok, name=None):
    body = {"parents": [parent], **({"name": name} if name else {})}
    return drive._req("POST", f"{drive.API}/files/{fid}/copy?supportsAllDrives=true&fields=id,name", tok, body)


def shortcut(target, parent, name, tok):
    return drive._req("POST", f"{drive.API}/files?supportsAllDrives=true&fields=id", tok,
                      {"name": name, "mimeType": "application/vnd.google-apps.shortcut", "parents": [parent],
                       "shortcutDetails": {"targetId": target}})


def month_folder(top_key, month, tok):
    """e.g. month_folder('01 Projects', '2026-11') -> id of Dizzy/01 Projects/2026-11"""
    t = load()
    return folder(month, t[top_key], tok)


def load():
    return json.load(open(TREE_FILE))


def tree():
    tok = _tok()
    t = {}
    root = folder("Dizzy", "root", tok)
    t["root"] = root
    for top, subs in LAYOUT.items():
        t[top] = folder(top, root, tok)
        for s in subs:
            t[f"{top}/{s}"] = folder(s, t[top], tok)
    json.dump(t, open(TREE_FILE, "w"), indent=1)
    os.chmod(TREE_FILE, 0o600)
    print(f"{len(t)} folders ready -> {TREE_FILE}")
    return t


DEST = {"broll": "02 B-roll Library", "proof": "03 Proof", "photo": PHOTOS_FOLDER, "brandkit": "05 Brand Kit",
        "reference": "06 References", "archive": "08 Archive"}


def _drop_entry(path_or_name):
    """Drive id (+ the dropped item it came with) for a file pulled from 00 Drop Here."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import de  # noqa: E402
    mp_path = os.path.join(de.DUMP_DIR, drive.DROP_MAP)
    mp = json.load(open(mp_path)) if os.path.exists(mp_path) else {}
    if path_or_name in mp:
        return path_or_name, mp[path_or_name]
    for p, v in mp.items():
        if os.path.basename(p) == os.path.basename(path_or_name):
            return p, v
    return None, None


def file_item(path_or_name, kind, where="", name=None, tags=None):
    """Move one dropped file to its place in the Dizzy tree.
    kind: project (where = topic; a dropped folder moves whole, with its assets) | broll | proof | photo | brandkit |
          reference | archive (where = category folder, e.g. "Work & Laptop", "Client Results", "Portraits", "Music").
    name: new file name (keep the extension). tags: JSON for the library catalog (broll/proof/photo)."""
    import datetime
    tok, t = _tok(), load()
    local, e = _drop_entry(path_or_name)
    if not e:
        sys.exit(f"not a file from 00 Drop Here: {path_or_name}")
    if kind == "project":
        today = datetime.date.today()
        month = folder(f"{today:%Y-%m}", t["01 Projects"], tok)
        title = f"{today:%Y-%m-%d} {where or os.path.splitext(os.path.basename(local))[0]}".strip()
        if e.get("top_name"):  # a whole dropped folder = one video + its assets: move the folder as is
            move(e["top"], month, tok, name=title)
            dest = e["top"]
        else:
            dest = folder(title, month, tok)
            move(e["id"], dest, tok, name=name)
        print(f"filed in 01 Projects/{today:%Y-%m}/{title}")
        return dest
    if kind == "hold":  # unclear item: park it where the dispatcher won't keep re-firing runs for it
        hold = folder(WAITING_FOLDER, t["00 Drop Here"], tok)
        move(e["id"], hold, tok, name=name)
        print(f"held in 00 Drop Here/{WAITING_FOLDER}")
        return hold
    top = DEST[kind]
    parent = t.get(f"{top}/{where}") or (folder(where, t[top], tok) if where else t[top])
    move(e["id"], parent, tok, name=name)
    if tags and kind in ("broll", "proof", "photo"):
        cat_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "library", "catalog.json")
        c = json.load(open(cat_path))
        meta = json.loads(tags) if isinstance(tags, str) else tags
        item = next((x for x in c if x["id"] == e["id"]), None)
        if not item:
            item = {"id": e["id"], "source": kind, "type": "image" if e.get("mime", "").startswith("image/") else "video"}
            c.append(item)
        item.update(meta | {"name": name or os.path.basename(local), "folder": f"/{top}/{where}".rstrip("/")})
        json.dump(c, open(cat_path, "w"), indent=1)
    print(f"filed in {top}/{where}".rstrip("/") + (f" as {name}" if name else ""))
    return parent


if __name__ == "__main__":
    a = sys.argv[1:]
    opt = lambda k, d=None: a[a.index(k) + 1] if k in a else d
    if a[0] == "tree":
        tree()
    elif a[0] == "show":
        for k, v in load().items():
            print(v, k)
    elif a[0] == "file":
        # drive_org.py file <local path or name> <kind> "<where>" [--name "<new name>"] [--tags '<json>']
        file_item(a[1], a[2], a[3] if len(a) > 3 and not a[3].startswith("--") else "", opt("--name"), opt("--tags"))
