"""Instagram's own licensed music, for the reel variant that tests "Instagram music" against Drive BGM / none.

  python3 -I tools/audio/ig_music.py search ["<words>"] [--mood <mood>] [--n 8]   # no words = trending for his account

Uses the Instagram Audio API (/ig_audio, music authorized for third-party use) with Dizzy's Meta token. Where the
earshot venv is installed (the Mac, or a cloud run after `skill_setup.sh sound --listen`), it downloads each track's
preview, drops songs with a singer (they fight his voice) and ranks the rest for --mood. Prints one JSON line per
track: audio_id, title, artist, seconds, and (when heard) mood score and vocals. Then attach the pick to a variant:
  python3 -I de.py reel A.mp4 B.mp4 C.mp4 --hooks "..." "..." "<hook A> + Instagram music" --ig-audio C=<audio_id>:25@A
C must be hook A's cut rendered WITHOUT BGM (Instagram mixes the music in; 25 = music volume under his voice at 100).
The track starts from its beginning (the API has no start offset), so prefer tracks that open on the groove.
"""
import json, os, subprocess, sys, tempfile, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
from epidemic import MOODS  # noqa: E402

sys.path.insert(0, ROOT)
from dizzy_profile import OWNER  # noqa: E402
IG = OWNER.get("instagram_user_id") or ""
CFG = os.path.expanduser("~/.config/distribution-engine")
EPY = os.path.expanduser("~/.venvs/earshot/bin/python")


def token():
    for n in ("meta_page_token",):
        p = os.path.join(CFG, n)
        if os.path.exists(p):
            return open(p).read().strip()
    sys.exit("no Meta page token in ~/.config/distribution-engine")


def search(q=None, n=25):
    p = {"audio_type": "music", "user_id": IG, "access_token": token()}
    if q:
        p["search_query"] = q
    d = json.loads(urllib.request.urlopen("https://graph.facebook.com/v24.0/ig_audio?" + urllib.parse.urlencode(p), timeout=30).read())
    return d.get("audio", [])[:n]


def hear(rows, mood):
    """Download previews and tag them (mood fit, vocals) with earshot; rows without a preview are kept unheard."""
    tmp = tempfile.mkdtemp()
    paths = {}
    for r in rows:
        if r.get("download_url"):
            p = os.path.join(tmp, f"{r['audio_id']}.m4a")
            try:
                urllib.request.urlretrieve(r["download_url"], p)
                paths[p] = r
            except Exception:
                pass
    if not paths:
        return rows
    out = os.path.join(tmp, "tags.json")
    taste = os.path.join(ROOT, "state", "music_taste.json")
    subprocess.run([EPY, "-I", os.path.join(HERE, "music_tag.py"), out, *paths, "--taste", taste],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for p, t in json.load(open(out)).items():
        r = paths[p]
        r["vocals_p"] = t["vocals_p"]
        r["mood_z"] = t["moods"].get(mood) if mood else None
        r["taste"] = t.get("taste")
    return rows


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] != "search":
        sys.exit(__doc__)
    q = a[1] if len(a) > 1 and not a[1].startswith("--") else None
    mood = a[a.index("--mood") + 1] if "--mood" in a else None
    if mood and mood not in MOODS:
        sys.exit(f"moods: {', '.join(MOODS)}")
    n = int(a[a.index("--n") + 1]) if "--n" in a else 8
    rows = search(q)
    if os.path.exists(EPY):
        rows = [r for r in hear(rows, mood) if r.get("vocals_p", 0) <= 0.08]
        if mood:
            rows.sort(key=lambda r: -((r.get("mood_z") or 0) + 10 * ((r.get("taste") or 0.6) - 0.6)))
    for r in rows[:n]:
        print(json.dumps({"audio_id": r["audio_id"], "title": r.get("title"), "artist": r.get("display_artist"),
                          "seconds": round((r.get("duration_in_ms") or 0) / 1000), "mood_z": r.get("mood_z"),
                          "vocals_p": r.get("vocals_p"), "taste": r.get("taste")}, ensure_ascii=False))
