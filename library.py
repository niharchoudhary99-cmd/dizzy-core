"""Search Nihar's tagged Drive media library (catalog.json) for B-roll, proof and portraits.

  python3 -I library.py search "laptop typing night" [--mood focused,calm] [--ideas hard-work,night-grind] [--min 6]
                                [--kind broll|proof_screenshot|testimonial_video|portrait|screen_recording]
                                [--vertical] [--min-seconds 3] [-n 8]
  python3 -I library.py reject <id> <idea>      Nihar swapped this clip out: never use it for that idea again
  python3 -I library.py get <id> <dest-dir>     download one file from Drive (cached in ~/Movies/DE Library/cache)
  python3 -I library.py peek <file> <in> <dur> <out.jpg>   4-frame strip of exactly the seconds you'll use (tags come
                                                from ONE thumbnail; a clip can drift to something else mid-way)

Scoring: tag matches count most, description words next. B-roll search only returns clean cutaways
(usable_as_broll) unless --kind says otherwise. Prints one line per hit: id, kind, shape, seconds, MB, description.
"""
import json, os, re, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
LIB = os.path.expanduser("~/Movies/DE Library")
CATALOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "library", "catalog.json")  # lives in the repo (shared by Mac + cloud)
CACHE = os.path.join(LIB, "cache")
STOP = {"a", "an", "the", "and", "or", "of", "to", "in", "on", "with", "my", "i", "is", "it", "for", "at", "you", "your"}


def load():
    return json.load(open(CATALOG))


def words(s):
    return {w for w in re.findall(r"[a-z0-9₹]+", (s or "").lower()) if w not in STOP}


def search(query, kind="broll", vertical=False, min_seconds=0.0, n=8, mood=(), ideas=(), min_score=0.0):
    """Score = objects/tags x3 + ideas x4 + mood x3 + description words + quality. Clips Nihar rejected for one of
    these ideas, talking-to-camera footage and clips flagged with on-screen text/other people's faces drop out.
    Below `min_score` nothing is returned: no B-roll beats wrong B-roll (Nihar, 2026-11-28)."""
    q = words(query)
    mood = {m.lower() for m in mood}
    ideas = {i.lower() for i in ideas}
    hits = []
    for x in load():
        if not x.get("tags") or x["tags"] == ["untaggable"]:
            continue
        if kind == "broll":
            if not x.get("usable_as_broll") or x.get("type") != "video":
                continue
            if set(x.get("avoid") or []) & {"talking-to-camera", "text-on-screen", "others-faces"}:
                continue
        elif kind and x.get("kind") != kind:
            continue
        if vertical and x.get("orientation") != "vertical":
            continue
        if x.get("type") == "video" and (x.get("seconds") or 0) < min_seconds:
            continue
        if ideas & {r.lower() for r in x.get("rejected_for") or []}:
            continue
        tags = {t.lower() for t in x["tags"]}
        tag_words = set().union(*(words(t) for t in tags)) if tags else set()
        x_ideas = {i.lower() for i in x.get("ideas") or []}
        idea_words = set().union(*(words(i) for i in x_ideas)) if x_ideas else set()
        x_mood = {m.lower() for m in x.get("mood") or []}
        score = (3 * len(q & tag_words) + 4 * len(ideas & x_ideas) + 2 * len(q & idea_words)
                 + 3 * len(mood & x_mood) + len(q & words(x.get("description"))))
        if "lips-moving" in (x.get("avoid") or []):
            score -= 2  # he talks off-camera: lips move under the voiceover, use only if nothing else fits
        if mood and x_mood and not (mood & x_mood):
            score -= 5  # right object, wrong feeling (a relaxed beach shot under a frustrated line) is a miss
        if score > 0:
            score += 0.5 * ((x.get("quality") or 3) - 3) + (0.5 if x.get("orientation") == "vertical" else 0)
            if score >= min_score:
                hits.append((score, x))
    hits.sort(key=lambda h: (-h[0], h[1].get("size_mb") or 0))
    for score, x in hits[:n]:
        segs = [s_ for s_ in (x.get("segments") or []) if s_.get("usable", True)]
        seg = " | best: " + "; ".join(f"{s_['start']:.0f}-{s_['end']:.0f}s {s_.get('shows', '')[:40]}" for s_ in segs[:2]) if segs else ""
        print(f"{score:5.1f}  {x['id']}  {x.get('kind') or x.get('type'):<17} {x.get('orientation') or '?':<10} "
              f"{(x.get('seconds') or 0):>6.1f}s  mood={','.join(x.get('mood') or [])[:30]}  ideas={','.join(x.get('ideas') or [])[:40]}"
              f"  {x.get('description', '')[:80]}{seg}")
    if not hits:
        print("no match above the bar — don't force a clip: stay on Nihar, use a proof screenshot or animate the words")


def reject(file_id, idea):
    """Nihar swapped this clip out for a line about <idea>: never pick it for that idea again."""
    c = load()
    for x in c:
        if x["id"] == file_id:
            x.setdefault("rejected_for", [])
            if idea not in x["rejected_for"]:
                x["rejected_for"].append(idea)
    json.dump(c, open(CATALOG, "w"), indent=1)
    print(f"{file_id}: won't be used for '{idea}' again")


def get(file_id, dest_dir):
    import drive  # noqa: E402
    os.makedirs(CACHE, exist_ok=True)
    os.makedirs(dest_dir, exist_ok=True)
    item = next((x for x in load() if x["id"] == file_id), None)
    if not item:
        sys.exit(f"{file_id} not in catalog")
    name = f"{file_id}{os.path.splitext(item['name'])[1].lower() or '.bin'}"
    cached = os.path.join(CACHE, name)
    if not os.path.exists(cached):
        import contextlib, io
        with contextlib.redirect_stdout(io.StringIO()):
            drive.get(file_id, cached + ".part")
        os.replace(cached + ".part", cached)
    out = os.path.join(dest_dir, name)
    if not os.path.exists(out):
        try:
            os.link(cached, out)
        except OSError:
            shutil.copy2(cached, out)
    print(out)


def peek(path, start, dur, out):
    import subprocess
    step = max(0.1, float(dur) / 4)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(start), "-t", str(dur), "-i", path,
                    "-vf", f"fps=1/{step:.3f},scale=270:-2,tile=4x1", "-frames:v", "1", out], check=True)
    print(out)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "search":
        opt = lambda k, d=None: a[a.index(k) + 1] if k in a else d
        split = lambda v: [x.strip() for x in (v or "").split(",") if x.strip()]
        search(a[1], kind=opt("--kind", "broll"), vertical="--vertical" in a,
               min_seconds=float(opt("--min-seconds", 0)), n=int(opt("-n", 8)),
               mood=split(opt("--mood")), ideas=split(opt("--ideas")), min_score=float(opt("--min", 0)))
    elif a[0] == "reject":
        reject(a[1], a[2])
    elif a[0] == "get":
        get(a[1], a[2])
    elif a[0] == "peek":
        peek(a[1], a[2], a[3], a[4])
