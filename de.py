#!/usr/bin/env python3
"""Distribution Engine — Mac command line (stdlib only).

  de.py ig <file> [<file> ...] --kind trial_reel|reel|story|carousel --at "2026-11-24 19:30"
        [--caption TEXT | --caption-file F] [--label L] [--slug S] [--cover IMG]
        [--collab handle ...] [--graduation MANUAL|SS_PERFORMANCE] [--no-feed] [--dry-run]
  de.py yt <file> --kind short|long --at "2026-11-24 19:30" --title T [--description D | --description-file F]
        [--tags a,b] [--thumbnail IMG] [--label L] [--slug S]
  de.py draft <file> [<file> ...] --kind ... [--at TIME] [--caption ...] [--label L] [--title T]
        -> into Nihar's review queue (one Telegram card at a time: Approve / Edit / Kill); Approve takes the next free slot
  de.py reel A.mp4 B.mp4 C.mp4 --hooks "…" "…" "…" --caption-file F --label "slug: Reel N" --slug S --source TAKE
        -> one card per reel: it runs as ONE trial reel and goes to the feed + Shorts by itself if it beats his usual views
  de.py gaps [--days 3]          empty slots vs the daily targets
  de.py schedule [add|remove|move] his posting schedule (change it only when he asks)
  de.py worker                  (runs every 5 min via launchd: heartbeat, inbox pull, YouTube uploads)
  de.py list
  de.py cancel <id>
  de.py events [<id>]
  de.py push-secrets            (one-time / after rotating a token)

Times are India time (IST) unless they carry their own offset.
"""
import argparse, datetime, json, mimetypes, os, re, shutil, subprocess, sys, tempfile, urllib.error, urllib.parse, urllib.request, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
CFG_DIR = os.path.expanduser("~/.config/distribution-engine")
TMP_DIR = os.path.join(HERE, "work", "tmp")   # converted JPEGs and previews (safe to delete)
sys.path.insert(0, HERE)
import dizzy_profile  # noqa: E402  (Nihar's values unless config.json says this is a client install)
API = dizzy_profile.API
KEY = open(os.path.join(CFG_DIR, "supabase_fn_key")).read().strip()
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
sys.path.insert(0, HERE)
import newsletter  # noqa: E402
sys.path.insert(0, os.path.join(HERE, "tools"))
import voice_lint  # noqa: E402
import qa  # noqa: E402
import r2  # noqa: E402
import tg  # noqa: E402


def api(action, **kw):
    req = urllib.request.Request(API, data=json.dumps({"action": action, **kw}).encode(), method="POST",
                                 headers={"x-de-key": KEY, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {"http_error": e.code, "body": e.read().decode()[:500]}


def when(s):
    d = datetime.datetime.fromisoformat(s.replace(" ", "T"))
    if d.tzinfo is None:
        d = d.replace(tzinfo=IST)
    return d


def text_arg(inline, path):
    if path:
        return open(path).read().strip()
    return inline


def probe_seconds(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         capture_output=True, text=True).stdout.strip()
    return float(out or 0)


def as_jpeg(local):
    """Instagram's API takes JPEG only: convert PNG/HEIC/WebP stills (macOS sips, quality 92)."""
    mt = mimetypes.guess_type(local)[0] or ""
    if not mt.startswith("image/") or mt == "image/jpeg":
        return local
    out = os.path.join(TMP_DIR, os.path.splitext(os.path.basename(local))[0] + ".jpg")
    os.makedirs(TMP_DIR, exist_ok=True)
    if shutil.which("sips"):  # macOS
        subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "92", local, "--out", out],
                       check=True, capture_output=True)
    else:  # Linux (cloud runs)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", local, "-q:v", "2", out], check=True, capture_output=True)
    return out


def upload(local):
    if not os.path.isfile(local):
        sys.exit(f"not found: {local}")
    local = as_jpeg(local)
    key = f"de/{datetime.date.today():%Y%m%d}/{uuid.uuid4().hex[:8]}-{os.path.basename(local).replace(' ', '_')}"
    status, body = r2.put(local, key)
    if status != 200:
        sys.exit(f"R2 upload failed for {local}: {status} {body}")
    kind = "video" if (mimetypes.guess_type(local)[0] or "").startswith("video") else "image"
    print(f"  uploaded {os.path.basename(local)} -> {key}")
    return {"key": key, "type": kind}


def qa_required(files, kind):
    """Nothing reaches Nihar unchecked (2026-12-04): every file must have passed tools/qa.py (watch, listen, read) and
    been signed off, as it is now. A re-render needs a fresh check."""
    bad = [(f, r) for f in files if (r := qa.gate(f))]
    if bad:
        sys.exit("QA GATE: not sent, nothing uploaded.\n" + "\n".join(f"  - {f}: {r}" for f, r in bad) +
                 f"\nRun: python3 -I tools/qa.py <file> --kind {kind} [--plan plan.json], look at every sheet, hear every "
                 f"flag, read the transcript, fix and repeat until MACHINE PASS, then sign off with --signoff "
                 f"--watched \"…\" --heard \"…\" --read \"…\".")


def cmd_ig(a):
    at = when(a.at)
    if a.kind != "carousel" and len(a.files) != 1:
        sys.exit("reels and stories take exactly one file")
    qa_required(a.files, a.kind)
    if a.kind in ("reel", "trial_reel") and not a.files[0].lower().endswith((".mp4", ".mov")):
        sys.exit("reels need a video file")
    media = [upload(f) for f in a.files]
    opts = {}
    if a.cover:
        opts["cover_key"] = upload(a.cover)["key"]
    if a.collab:
        opts["collaborators"] = a.collab
    if a.graduation:
        opts["graduation"] = a.graduation
    if a.no_feed:
        opts["share_to_feed"] = False
    r = api("enqueue", platform="instagram", kind=a.kind, scheduled_at=at.isoformat(),
            caption=text_arg(a.caption, a.caption_file), media=media, options=opts,
            dry_run=a.dry_run, label=a.label, idea_slug=a.slug)
    print(json.dumps(r, indent=1, default=str))


def cmd_yt(a):
    import youtube  # local module: resumable upload with publishAt
    at = when(a.at)
    qa_required([a.file], "long")
    res = youtube.upload(a.file, title=a.title, description=text_arg(a.description, a.description_file) or "",
                         tags=[t.strip() for t in (a.tags or "").split(",") if t.strip()],
                         publish_at=at, thumbnail=a.thumbnail)
    print(f"  YouTube video {res['id']} uploaded, goes public {at:%d %b %H:%M} IST")
    r = api("enqueue", platform="youtube", kind=a.kind, scheduled_at=at.isoformat(), caption=a.title,
            label=a.label, idea_slug=a.slug, platform_media_id=res["id"],
            permalink=f"https://youtu.be/{res['id']}")
    print(json.dumps(r, indent=1, default=str))


PREVIEW_DIR = os.path.join(HERE, "previews")
INBOX_DIR = os.path.join(HERE, "inbox")
DUMP_DIR = os.path.expanduser("~/Movies/DE Inbox")      # big footage: Osmo / phone dumps (local, no cloud storage)
LIBRARY_DIR = os.path.expanduser("~/Movies/DE Library")  # evergreen B-roll, portraits, proof — never auto-deleted


def make_preview(path):
    """Small copy for Telegram (bots can upload up to 50 MB). Long videos get the first 3 minutes."""
    os.makedirs(PREVIEW_DIR, exist_ok=True)
    out = os.path.join(PREVIEW_DIR, uuid.uuid4().hex[:8] + ".mp4")
    dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                         "-of", "default=nw=1:nk=1", path]).strip() or 0)
    cut = ["-t", "180"] if dur > 180 else []
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, *cut, "-vf", "scale='min(540,iw)':-2",
                    "-c:v", "libx264", "-preset", "veryfast", "-b:v", "1200k", "-c:a", "aac", "-b:a", "96k",
                    "-movflags", "+faststart", out], check=True)
    wh = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                  "stream=width,height", "-of", "csv=p=0", out]).decode().strip().split(",")
    return out, dur > 180, int(wh[0]), int(wh[1]), min(dur, 180)


def make_preview_small(path, max_mb=18):
    """Preview a Telegram can fetch from a link (20 MB cap for links): 540p, bitrate sized to the length."""
    dur = probe_seconds(path)
    keep = min(dur, 180)
    br = max(350, min(1200, int(max_mb * 8192 / max(keep, 1)) - 110))
    os.makedirs(PREVIEW_DIR, exist_ok=True)
    out = os.path.join(PREVIEW_DIR, uuid.uuid4().hex[:8] + ".mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-t", str(keep), "-vf", "scale='min(540,iw)':-2",
                    "-c:v", "libx264", "-preset", "veryfast", "-b:v", f"{br}k", "-maxrate", f"{int(br * 1.3)}k",
                    "-bufsize", f"{br * 2}k", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", out], check=True)
    wh = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                  "stream=width,height", "-of", "csv=p=0", out]).decode().strip().split(",")
    return out, dur > 180, int(wh[0]), int(wh[1]), keep


def upload_preview(local):
    key = f"previews/{datetime.date.today():%Y%m%d}/{uuid.uuid4().hex[:8]}-{os.path.basename(local).replace(' ', '_')}"
    status, body = r2.put(local, key)
    if status != 200:
        sys.exit(f"R2 preview upload failed: {status} {body}")
    return key


def voice_gate(a, platform):
    """Nihar's voice rules that code can check (tools/voice_lint.py): run on every caption, newsletter and YouTube
    title/description BEFORE anything is uploaded. An error refuses the draft; fix the text and run again."""
    text = text_arg(a.caption, a.caption_file)
    if platform == "email" and a.files:
        text = open(a.files[0]).read()
    parts = []  # (text, kind, label)
    if platform == "email":
        nl = newsletter.parse(text or "")
        parts += [(nl["subject"], "subject", "subject"), (nl.get("preview") or "", "subject", "preview"),
                  (nl["body"], "newsletter", "body")]
    else:
        parts.append((text or "", a.kind, "caption"))
    if platform == "youtube":
        parts += [(a.title or "", a.kind, "title"), (text_arg(a.description, a.description_file) or "", a.kind, "description")]
    past = ()
    if platform == "email":
        try:
            past = api("nl-callbacks").get("callbacks", [])
        except SystemExit:
            raise
        except Exception:  # noqa: BLE001 - the reuse check is a bonus; the rest still runs
            past = ()
    errs = []
    for t, k, label in parts:
        if not (t or "").strip():
            continue
        e, w = voice_lint.lint(t, k, past)
        for x in w:
            print(f"  voice warning ({label}): {x}", file=sys.stderr)
        errs += [f"{label}: {x}" for x in e]
    if errs:
        sys.exit("VOICE CHECK FAILED (nothing was uploaded; fix the text and run again, these rules have no exceptions):\n"
                 + "\n".join(f"  - {x}" for x in dict.fromkeys(errs)))


def cmd_draft(a, ready=True, extra_opts=None):
    """Upload, create a draft and put it in Nihar's review queue (ONE card on his screen at a time).
    Returns the post id. `ready=False` = don't show it yet (reel families are grouped first, see cmd_reel)."""
    platform = "youtube" if a.kind in ("short", "long") else "email" if a.kind == "newsletter" else "instagram"
    if a.at:
        at, auto = when(a.at), False
    else:
        t = api("next-slot", platform=platform, kind=a.kind).get("t")
        if not t:
            sys.exit("no free slot for this kind")
        at, auto = datetime.datetime.fromisoformat(t.replace("Z", "+00:00")), True
    if a.kind == "story":
        if not 1 <= len(a.files) <= 10:
            sys.exit("a story sequence takes 1-10 frames")
        for f in a.files:
            if (mimetypes.guess_type(f)[0] or "").startswith("video") and probe_seconds(f) > 60:
                sys.exit(f"story frames must be 60 s or less: {f}")
    if platform != "email":
        qa_required(a.files, a.kind)
    voice_gate(a, platform)
    media = [upload(f) for f in a.files] if platform != "email" else []
    opts = {"auto_slot": auto, **(extra_opts or {})}
    if getattr(a, "replaces", None):  # a redo after his edit note: counts as "approved after edits", not first time
        opts["replaces"] = a.replaces
    if a.source:
        opts["source_files"] = [os.path.abspath(x) for x in a.source]
    if getattr(a, "shots", None):  # the B-roll shot list, so an edit note like "swap 3" knows what scene 3 was
        opts["shots"] = [{k: s_.get(k) for k in ("n", "at", "dur", "line", "clip_id", "in", "feeling", "idea")}
                         for s_ in json.load(open(a.shots))]
    if platform == "youtube":
        opts.update({"local_path": os.path.abspath(a.files[0]), "title": a.title or a.label or "",
                     "description": text_arg(a.description, a.description_file) or "", "tags": a.tags or ""})
    if a.dm:
        if platform != "instagram":
            sys.exit("--dm is Instagram only")
        opts["dm"] = parse_dm(a.dm) | {"follow_gate": a.dm_followers_only, "trigger": "dm" if a.kind == "story" else "comment"}
        if a.kind == "story" and not opts["dm"]["keywords"]:
            sys.exit("a story's --dm needs a keyword (people reply it to the story)")
    caption = text_arg(a.caption, a.caption_file)
    if platform == "email" and a.files:
        caption = open(a.files[0]).read()
    if platform == "email":
        nl = newsletter.parse(caption or "")
        if a.audience:
            nl["audience"] = a.audience
        opts["email"] = {k: nl[k] for k in ("subject", "preview", "audience")} | {"html": newsletter.to_html(nl["body"], nl["preview"])}
        caption = nl["body"]
    # the review card (shown later by the edge functions, one at a time)
    slot = at.astimezone(IST).strftime("%a %d %b %H:%M")
    head = f"{a.kind.replace('_', ' ')} · {'next free slot' if auto else 'fixed'}: {slot} IST" + (" · DRY RUN" if a.dry_run else "")
    if a.label:
        head += f"\n{a.label}"
    if opts.get("email"):
        e_ = opts["email"]
        head += f"\n📧 To: {aud_label(e_['audience'])}\nSubject: {e_['subject']}" + (f"\nPreview: {e_['preview']}" if e_["preview"] else "")
    if opts.get("dm"):
        d_ = opts["dm"]
        head += f"\n💬 {'Story reply' if d_.get('trigger') == 'dm' else 'Comment'} {', '.join(d_['keywords']) or 'anything'} → DM{' (followers only)' if d_['follow_gate'] else ''}: {d_['dm_text'][:80]}{' + link' if d_.get('link_url') else ''}"
    body = caption or (a.title or "")
    card = {"text": f"{head}\n\n{body}" if body else head}
    tmp = []
    if platform != "email":
        first = a.files[0]
        if media[0]["type"] == "video" and len(a.files) == 1:
            prev, trimmed, w, h, pdur = make_preview_small(first)
            tmp.append(prev)
            card.update({"video": upload_preview(prev), "width": w, "height": h, "duration": int(pdur)})
            if trimmed:
                card["text"] += "\n\n(preview shows the first 3 min)"
        elif len(a.files) > 1:
            album = []
            for f, m in zip(a.files[:10], media[:10]):
                if m["type"] == "video":
                    pv = make_preview_small(f, max_mb=8)[0]
                    tmp.append(pv)
                    album.append({"type": "video", "key": upload_preview(pv)})
                else:
                    album.append({"type": "photo", "key": m["key"]})
            card["album"] = album
        else:
            card["photo"] = media[0]["key"]
    if getattr(a, "storyboard", None):  # numbered cutaways: shown on demand from the card ("🧩 Storyboard")
        card["storyboard"] = upload_preview(as_jpeg(a.storyboard))
    opts["card"] = card
    r = api("enqueue", platform=platform, kind=a.kind, status="draft", scheduled_at=at.isoformat(),
            caption=caption if platform != "youtube" else (a.title or caption), media=media, options=opts,
            label=a.label, idea_slug=a.slug, dry_run=a.dry_run)
    for t_ in tmp:
        os.remove(t_)
    pid = r.get("id")
    if not pid:
        sys.exit(f"draft failed: {r}")
    if ready:
        api("card-ready")
    print(f"draft #{pid} queued for review ({slot} IST)")
    return pid


VAR_MAX = 3            # versions of one idea (Nihar, 2026-12-04: "three entirely different variations")
VAR_SKIP_S = 4.0       # the opening lines are the hooks; overlap is measured on what comes after
VAR_MAX_SHARED = 0.35  # a version may share at most 35% of its spoken 5-word runs with another version


def _spoken(words_json, skip=VAR_SKIP_S):
    w = json.load(open(words_json))
    w = w if isinstance(w, list) else w.get("words", [])
    toks = [re.sub(r"[^\w']", "", (x.get("w") or x.get("text") or "")).lower() for x in w if float(x.get("s", 0)) >= skip]
    return [t for t in toks if t]


def _shared(a_toks, b_toks, n=5):
    """Share of the shorter version's 5-word runs that also occur in the other one."""
    ga = {tuple(a_toks[i:i + n]) for i in range(len(a_toks) - n + 1)}
    gb = {tuple(b_toks[i:i + n]) for i in range(len(b_toks) - n + 1)}
    small = min(len(ga), len(gb))
    return len(ga & gb) / small if small else 0.0


def _check_variations(a):
    """Versions of one idea must be different videos, not copies with a new first line. From 1 Dec 2026 Instagram gave
    every hook copy (same body after a new opening) exactly 0 views, and its guidelines treat a video that is
    'virtually the same' once your change is removed as the same video. So each version needs its own hook, its own
    middle (what he says), its own look, its own music and its own caption + on-screen text; this refuses near-copies."""
    n = len(a.files)
    if n > VAR_MAX:
        sys.exit(f"at most {VAR_MAX} versions of one idea")
    need = {"--hooks": a.hooks, "--words": a.words, "--looks": a.looks, "--music": a.music, "--captions": a.captions}
    for flag, vals in need.items():
        if not vals or len(vals) != n:
            sys.exit(f"{n} versions need {n} {flag} (one per version, in the same order as the files)")
    for flag in ("--hooks", "--looks", "--music", "--captions"):
        vals = [re.sub(r"\s+", " ", v.strip().lower()) for v in need[flag]]
        if len(set(vals)) != n:
            sys.exit(f"{flag}: every version needs its own (two are the same). Three versions = three different videos.")
    toks = [_spoken(w) for w in a.words]
    for i in range(n):
        if len(toks[i]) < 8:
            sys.exit(f"version {'ABC'[i]}: its words.json has almost no speech after the hook; transcribe the final render")
    worst = []
    for i in range(n):
        for j in range(i + 1, n):
            sh = _shared(toks[i], toks[j])
            if sh > VAR_MAX_SHARED:
                worst.append(f"{'ABC'[i]} and {'ABC'[j]} share {sh:.0%} of what he says after the hook")
    if worst:
        sys.exit("too close to post as separate trial reels (Instagram treats them as one video and gives the copies 0 "
                 "views): " + "; ".join(worst) + f". Max {VAR_MAX_SHARED:.0%}. Build each middle from a different "
                 "explanation, example or part of the take (his 'say it 3 ways' or the long recording), not the same cut.")


def cmd_reel(a):
    """One idea = one review card. Either ONE reel (one trial reel, to the feed if it beats his usual trial views), or
    up to 3 VERSIONS of the idea that are entirely different videos (own hook, middle, B-roll, music, captions, look,
    on-screen text and caption; checked by _check_variations). Versions post as trial reels about a day apart and the
    best one at 24 h goes to the feed + YouTube Shorts. Hook copies (same body, new first line) are refused: they got
    0 views from 1 Dec 2026."""
    hooks = a.hooks or []
    if len(a.files) > 1:
        _check_variations(a)
    ig = {}  # --ig-audio C=<audio id>[:<music volume 1-100>][@A]: version C gets Instagram's own music, mixed by Instagram
    for spec in a.ig_audio or []:
        m = re.match(r"^([A-E])=([0-9]+)(?::([0-9]{1,3}))?(?:@([A-E]))?$", spec.strip())
        if not m:
            sys.exit(f"--ig-audio {spec!r}: use C=<audio id>[:<music volume>][@<twin version with Drive BGM, for YouTube>]")
        ig[m.group(1)] = {"audio_id": m.group(2), "audio_volume": int(m.group(3) or 25), "video_volume": 100,
                          **({"short_from": m.group(4)} if m.group(4) else {})}
    ids = []
    for i, f in enumerate(a.files):
        L = "ABCDE"[i]
        v = argparse.Namespace(**vars(a))
        many = len(a.files) > 1
        # CoolMerry installs have no trial reels: each reel (or version) is a normal reel in the next reel slot
        v.files, v.kind, v.at = [f], ("reel" if dizzy_profile.CONFIG.get("publisher") == "coolmerry" else "trial_reel"), None
        v.label = (f"{a.label} · version {L}" if a.label else f"version {L}") if many else a.label
        if many:  # each version carries its own caption
            v.caption, v.caption_file = (a.captions[i], None) if not os.path.isfile(a.captions[i]) else (None, a.captions[i])
        v.storyboard = a.storyboard if i == 0 else None
        v.shots = a.shots if i == 0 else None
        v.title = v.description = v.description_file = v.tags = v.audience = None
        extra = {"hook": hooks[i][:200]} if i < len(hooks) else {}
        if many:
            extra["look"] = a.looks[i][:200]
            extra["music"] = a.music[i][:200]
        if a.yt_title:
            extra["yt_title"] = a.yt_title
        if a.no_short:
            extra["no_short"] = True
        if L in ig:
            extra["ig_audio"] = ig[L]
        ids.append(cmd_draft(v, ready=False, extra_opts=extra))
    api("family-set", ids=ids, hooks=hooks)
    api("card-ready")
    print(f"reel #{ids[0]} queued for review" + (f" ({len(ids)} versions, posted about a day apart)" if len(ids) > 1 else ""))


def cmd_learnstats(a):
    """For the weekly learning review: approvals first time vs after edits vs kills (this period and the one before),
    his edit notes and kill reasons, and every resolved hook test with each variant's numbers."""
    r = api("learn-stats", days=a.days)
    if "score" not in r:
        sys.exit(r)
    for k in ("this", "prev"):
        sc = (r["score"] or {}).get(k) or {}
        dec = sc.get("first_time", 0) + sc.get("edited", 0) + sc.get("killed", 0)  # edited = cards sent back at least once
        rate = f"{100 * sc.get('first_time', 0) / dec:.0f}%" if dec else "n/a"
        print(f"{'last' if k == 'this' else 'previous'} {a.days} days: first-time {sc.get('first_time', 0)}, after edits {sc.get('after_edit', 0)}, "
              f"killed {sc.get('killed', 0)}, cards sent back for edits {sc.get('edited', 0)} ({sc.get('edit_notes', 0)} notes) -> first-time rate {rate}")
    print("\nEDIT NOTES")
    for e in r["edits"]:
        print(f"  {e['at'][:16]} #{e['post_id']} {e['kind']} {e.get('label') or ''}: {e.get('note') or '(voice note, no transcript)'}")
    print("\nKILL REASONS")
    for k in r["kill_reasons"]:
        print(f"  {k['at'][:16]} {k['reason']}   <- about: {k['killed_msg'][:80]}")
    print("\nHOOK TESTS (resolved)")
    fam = None
    for t in r["hook_tests"]:
        if t["family"] != fam:
            fam = t["family"]
            print(f"  family {fam} ({t.get('idea_slug') or ''})")
        print(f"    {'WIN ' if t['winner'] else '    '}{t['variant']}: {t.get('views')} views, {t.get('avg_watch_s')} s avg, {t.get('shares')} shares | {t.get('hook') or t.get('label')}")


DOW = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]


def cmd_schedule(a):
    """Nihar's posting schedule (the slots). He decides it; change it only when he asks."""
    kw = {"op": a.op}
    if a.op == "add":
        if not (a.platform and a.kind and a.at):
            sys.exit("schedule add needs --platform --kind --at HH:MM [--days Mon,Wed,Fri]")
        kw.update(platform=a.platform, kind=a.kind, at_ist=a.at)
    if a.op in ("remove", "move"):
        if not a.id:
            sys.exit(f"schedule {a.op} needs --id (from: de.py schedule)")
        kw["id"] = a.id
        if a.at:
            kw["at_ist"] = a.at
    if a.days is not None:
        kw["dow"] = [DOW.index(d.strip()[:3].title()) for d in a.days.split(",") if d.strip()] if a.days != "daily" else []
    r = api("schedule", **kw)
    if r.get("error") or r.get("http_error"):
        sys.exit(f"schedule: {r}")
    for m in r.get("moved_posts", []):
        t0 = datetime.datetime.fromisoformat(m["from"].replace("Z", "+00:00")).astimezone(IST).strftime("%a %d %b %H:%M")
        t1 = datetime.datetime.fromisoformat(m["to"].replace("Z", "+00:00")).astimezone(IST).strftime("%a %d %b %H:%M")
        print(f"moved approved post #{m['id']}: {t0} -> {t1} IST")
    by = {}
    for sl in r.get("slots", []):
        d = "daily" if not sl["dow"] else "/".join(DOW[x] for x in sl["dow"])
        by.setdefault((sl["platform"], sl["kind"]), []).append(f"{sl['at_ist']} ({d}, id {sl['id']})" if sl["dow"] else f"{sl['at_ist']} (id {sl['id']})")
    print("schedule (IST):")
    for (pl, k), times in by.items():
        print(f"  {pl} {k} x{len(times)}: " + ", ".join(times))


def cmd_gaps(a):
    """What the next days need: empty slots per day and kind, and what is already waiting for review."""
    r = api("gaps", days=a.days)
    by = {}
    for sl in r.get("slots", []):
        t = datetime.datetime.fromisoformat(sl["slot_at"].replace("Z", "+00:00")).astimezone(IST)
        k = (t.strftime("%a %d %b"), sl["kind"])
        f, n = by.get(k, (0, 0))
        by[k] = (f + (1 if sl["filled"] else 0), n + 1)
    day = None
    for (d, kind), (f, n) in by.items():
        if d != day:
            print(d)
            day = d
        flag = "" if f == n else f"  ← {n - f} empty"
        print(f"   {kind:<11} {f}/{n}{flag}")
    w = {x["kind"]: x["n"] for x in r.get("waiting", [])}
    print("waiting for review / being redone:", ", ".join(f"{n} {k}" for k, n in w.items()) or "nothing")
    print("targets = his schedule (de.py schedule shows it): every trial reel a different video (an idea's 2-3 versions "
          "post a day apart; never hook copies); the best version, or a single reel that beats his usual views, goes to "
          "the feed + Shorts automatically. Quality first: an empty slot beats a weak piece.")


AUD_LABEL = {"engaged30": "people who opened or clicked in the last 30 days", "all": "your whole list"}


def aud_label(a):
    return AUD_LABEL.get(a, f"tag \"{a[4:]}\"" if a.startswith("tag:") else a)


def cmd_audience(a):
    """Change who a queued newsletter goes to: engaged30 | all | tag:<name>."""
    if a.audience not in ("engaged30", "all") and not a.audience.startswith("tag:"):
        sys.exit("audience: engaged30 | all | tag:<name>")
    r = api("set-audience", id=a.id, audience=a.audience)
    print(r)


def parse_dm(spec):
    """'GUIDE, PLAYBOOK | Here's the guide | https://x.y' -> rule fields."""
    parts = [x.strip() for x in spec.split("|")]
    kws = [] if parts[0].upper() in ("", "ANY") else [k.strip() for k in parts[0].split(",") if k.strip()]
    text = parts[1] if len(parts) > 1 and parts[1] else "Here you go 👇"
    link = next((x for x in parts[2:] if x.startswith("http")), None)
    return {"keywords": kws, "dm_text": text, "link_url": link}


def cmd_dm(a):
    if a.action == "list":
        for r in api("dm-list"):
            where = "DMs/story replies" if r.get("trigger") == "dm" else ("on " + r["media_id"]) if r["media_id"] else ("post #" + str(r["post_id"])) if r["post_id"] else "every post"
            print(f"#{r['id']} {where}"
                  f" · {', '.join(r['keywords']) or 'any'} · sent {r['sent_count']}{' · followers only' if r['follow_gate'] else ''}")
    elif a.action == "add":
        if not a.spec:
            sys.exit('--spec "KEYWORD | DM text | link" required')
        print(api("dm-create", media_id=a.media, **parse_dm(a.spec), follow_gate=a.followers_only, trigger=a.trigger, hours=a.hours))
    elif a.action == "stop":
        print(api("dm-stop", id=a.rule))
    elif a.action == "tick":
        print(api("dm-tick"))


def cmd_media(a):
    """Recent Instagram posts (id, date, type, caption start) so the brain can find "my latest reel" etc."""
    tok = open(os.path.join(CFG_DIR, "meta_page_token")).read().strip()
    q = urllib.parse.urlencode({"fields": "id,timestamp,media_product_type,is_shared_to_feed,caption,permalink,comments_count",
                                "limit": a.n, "access_token": tok})
    d = json.loads(urllib.request.urlopen(f"https://graph.facebook.com/v24.0/{dizzy_profile.OWNER.get('instagram_user_id')}/media?{q}", timeout=30).read())
    for m in d.get("data", []):  # never print the raw response (paging URLs carry the token)
        kind = "post" if m.get("media_product_type") != "REELS" else "trial_reel" if m.get("is_shared_to_feed") is False else "reel"
        cap = (m.get("caption") or "").replace("\n", " ")[:90]
        print(f"{m['id']}  {m['timestamp'][:16]}  {kind:<10} comments:{m.get('comments_count', 0):<3} {m.get('permalink', '')}  | {cap}")


def low_battery_check():
    """While a job runs: warn once (per 30 min) if the battery is low and not charging."""
    on_batt, pct = battery()
    if on_batt and pct is not None and pct <= 20 and brain_running() and stamp("low_battery_warn", 1800):
        tg.send_text(f"🔋 Your Mac is at {pct}% and I'm still working. Plug it in, or the job stops when it sleeps or dies.")


def runner():
    """'mac' (default) or 'cloud': who does the heavy work. Set with `de.py runner cloud|mac`."""
    try:
        return json.load(open(os.path.join(CFG_DIR, "config.json"))).get("runner", "mac")
    except Exception:  # noqa: BLE001
        return "mac"


def cmd_runner(a):
    p = os.path.join(CFG_DIR, "config.json")
    cfg = json.load(open(p)) if os.path.exists(p) else {}
    cfg["runner"] = a.mode
    json.dump(cfg, open(p, "w"), indent=1)
    print(api("cloud", op="runner", mode=a.mode))
    # the Mac worker only runs while the Mac is the runner: cloud mode leaves nothing ticking on the Mac
    plist = os.path.expanduser("~/Library/LaunchAgents/com.nihar.distribution-engine.worker.plist")
    if sys.platform == "darwin" and os.path.exists(plist):
        dom = f"gui/{os.getuid()}"
        subprocess.run(["launchctl", "bootout", dom, plist], capture_output=True)
        if a.mode == "mac":
            subprocess.run(["launchctl", "bootstrap", dom, plist], capture_output=True)
        print("Mac worker:", "on (every 5 min)" if a.mode == "mac" else "off")


def cmd_worker(a):
    """Mac (launchd, every 5 min): heartbeat, pull inbox, YouTube uploads, start the brain.
    Cloud (`--cloud`, at the start of each cloud run): same pulls, plus raw footage from the Drive DE Inbox; no brain
    (the cloud session itself is the brain)."""
    cloud = getattr(a, "cloud", False)
    if not cloud and runner() == "cloud":
        return  # the cloud does the work now; the Mac stays out of the way
    api("heartbeat", host="cloud" if cloud else os.uname().nodename)
    os.makedirs(INBOX_DIR, exist_ok=True)
    os.makedirs(DUMP_DIR, exist_ok=True)
    # 1. Telegram inbox -> local folder
    items = api("inbox-new")
    done = []
    for it in items if isinstance(items, list) else []:
        base = os.path.join(INBOX_DIR, f"{int(it['id']):05d}")
        if it.get("r2_key"):
            url = r2.presign("GET", it["r2_key"], 600)
            dest = f"{base}-{it.get('file_name') or 'file'}"
            urllib.request.urlretrieve(url, dest)
        if it.get("text"):
            open(base + ".txt", "w").write(it["text"])
        done.append(it["id"])
    if done:
        api("inbox-mark", ids=done, status="pulled")
        print(f"pulled {len(done)} inbox item(s)")
    if cloud:
        # every cloud run is a fresh machine (inbox/ is gitignored): items an EARLIER run pulled or deferred have no
        # local file here, so a deferred voice note or brief could never be read again (2026-12-02 audit). Restore them.
        pend = api("pending")
        back = 0
        for it in (pend.get("inbox", []) if isinstance(pend, dict) else []):
            base = os.path.join(INBOX_DIR, f"{int(it['id']):05d}")
            if it.get("text") and not os.path.exists(base + ".txt"):
                open(base + ".txt", "w").write(it["text"])
                back += 1
            dest = f"{base}-{it.get('file_name') or 'file'}"
            if it.get("r2_key") and not os.path.exists(dest):
                try:
                    urllib.request.urlretrieve(r2.presign("GET", it["r2_key"], 600), dest)
                    back += 1
                except Exception as e:  # noqa: BLE001 (R2 may have expired it; the chat log still has its text)
                    print(f"inbox #{it['id']}: file not restorable ({e})")
        for e in (pend.get("edits", []) if isinstance(pend, dict) else []):  # voice edit notes: inbox/<inbox id>-<name>
            dest = os.path.join(INBOX_DIR, f"{int(e['inbox_id'] or 0):05d}-{e.get('file_name') or 'file'}")
            if e.get("inbox_id") and e.get("r2_key") and not os.path.exists(dest):
                try:
                    urllib.request.urlretrieve(r2.presign("GET", e["r2_key"], 600), dest)
                    back += 1
                except Exception as ex:  # noqa: BLE001
                    print(f"edit #{e['id']}: voice note not restorable ({ex})")
        if back:
            print(f"restored {back} file(s) of inbox items from earlier runs")
        import drive
        try:
            drive.inbox_pull(DUMP_DIR)  # raw takes uploaded to Google Drive -> DE Inbox
        except Exception as e:  # noqa: BLE001
            print("drive inbox pull failed:", e)
    else:
        low_battery_check()
        maybe_start_brain()
        if stamp("cleanup", 86400):
            cleanup_raw()
    # 2. approved YouTube posts -> upload with publishAt
    import youtube
    # a CoolMerry install posts YouTube through the Social Planner (de-publisher), not from here
    for p in (api("youtube-due") if dizzy_profile.CONFIG.get("publisher") != "coolmerry" else []) or []:
        o = p.get("options") or {}
        at = datetime.datetime.fromisoformat(p["scheduled_at"].replace("Z", "+00:00"))
        if at < datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=20):
            t = api("next-slot", platform="youtube", kind=p["kind"]).get("t")
            at = datetime.datetime.fromisoformat(t.replace("Z", "+00:00"))
        path = o.get("local_path")
        tmp = None
        if not path or not os.path.exists(path):
            tmp = path = os.path.join(INBOX_DIR, f"yt-{p['id']}.mp4")
            urllib.request.urlretrieve(r2.presign("GET", p["media"][0]["key"], 3600), path)
        try:
            res = youtube.upload(path, title=o.get("title") or p.get("caption") or p.get("label") or "Untitled",
                                 description=o.get("description", ""),
                                 tags=[t.strip() for t in (o.get("tags") or "").split(",") if t.strip()],
                                 publish_at=at)
            api("mark", id=p["id"], status="scheduled_native", platform_media_id=res["id"],
                permalink=f"https://youtu.be/{res['id']}", scheduled_at=at.isoformat())
            for m in p.get("media") or []:
                if not api("key-in-use", key=m["key"], id=p["id"]).get("in_use"):  # a trial winner's file is shared with its feed reel
                    r2.delete(m["key"])
            tg.send_text(f"📺 #{p['id']} uploaded to YouTube, goes public {at.astimezone(IST):%a %d %b %H:%M} IST\nhttps://youtu.be/{res['id']}")
        except Exception as e:  # noqa: BLE001
            api("mark", id=p["id"], status="failed", error=str(e)[:300])
            tg.send_text(f"❌ #{p['id']} YouTube upload failed: {str(e)[:300]}")
        finally:
            if tmp and os.path.exists(tmp):
                os.remove(tmp)


def cmd_pending(a):
    print(json.dumps(api("pending"), indent=1, default=str))


def cmd_ideas(a):
    """Send an EXTRACT idea list with Develop buttons. ideas.json = [{n,title,angle,belief_shift,layer,big,story}]"""
    ideas = json.load(open(a.file))
    r = api("ideas-create", inbox_ids=a.inbox, ideas=ideas)
    bid = r["id"]
    lines = [f"💡 {len(ideas)} idea(s) from your drop (list #{bid}). Tap the ones to develop:\n"]
    for i in ideas:
        lines.append(f"{i['n']}. {i['title']}" + (f"\n   {i['angle']}" if i.get("angle") else "")
                     + (f"\n   FROM → TO: {i['belief_shift']}" if i.get("belief_shift") else ""))
    kb = [[{"text": f"Develop {i['n']}", "callback_data": f"pk:{bid}:{i['n']}"}] for i in ideas]
    kb.append([{"text": "🏦 Bank all for later", "callback_data": f"bk:{bid}:0"}])
    res = tg._post_json("sendMessage", {"chat_id": tg.CHAT, "text": "\n".join(lines)[:4000], "reply_markup": {"inline_keyboard": kb}})
    api("ideas-set-msg", id=bid, message_id=res["result"]["message_id"])
    api("inbox-mark", ids=a.inbox, status="processed", outcome=f"delivered idea list #{bid}")
    print(f"idea list #{bid} sent")


def _probe(path):
    try:
        o = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration",
                                       "-of", "json", path], capture_output=True, text=True).stdout)
        st = o["streams"][0]
        return st["width"], st["height"], float(o["format"]["duration"])
    except Exception:  # noqa: BLE001
        return None, None, None


def cmd_say(a):
    text = " ".join(a.text)
    if a.video:
        qa_required(a.video, "ad")
    for v in a.video or []:  # finished ad/creative previews (2026-12-02): plain videos, no approve buttons
        w, h, d = (_probe(v) if "_probe" in globals() else (None, None, None))
        tg.send_video(v, os.path.basename(v), width=w, height=h, duration=d)
    tg.send_text(text)


def cmd_chat(a):
    """The conversation so far (both sides, IST), so a fresh cloud run knows what it already said and asked."""
    rows = api("chat-recent", hours=a.hours, limit=a.n)
    if not isinstance(rows, list):
        return print(rows)
    rows.sort(key=lambda r: r["at"])
    rows = [r for r in rows if not (r["dir"] == "out" and (r.get("text") or "").startswith(("Saved to inbox", "🧠 On it")))]
    for r in rows:
        t = datetime.datetime.fromisoformat(r["at"].replace("Z", "+00:00")).astimezone(IST).strftime("%d %b %H:%M")
        who = "Nihar" if r["dir"] == "in" else "Dizzy"
        rep = f'  ↳ replying to: "{(r.get("reply_text") or "").strip()[:120]}"' if r.get("reply_to") and r.get("reply_text") else ""
        print(f"[{t}] {who}: {(r.get('text') or '').strip()}" + (f"\n{rep}" if rep else ""))
    if not rows:
        print("(no messages in this window)")


def cmd_notes(a):
    """Dizzy's own running notes between cloud runs: ongoing tasks, what it asked and is waiting on, promises made."""
    if a.op == "set":
        text = open(a.file).read() if a.file else " ".join(a.text)
        print(api("notes-set", text=text))
    else:
        n = api("notes-get")
        print(f"(last updated {n.get('at')})\n{n.get('text') or '(empty)'}")


def cmd_heard(a):
    """Attach a voice note's transcript to its chat line (tg message id is on the inbox row)."""
    print(api("chat-heard", message_id=a.message_id, text=" ".join(a.text)))


def cmd_done(a):
    if a.what == "inbox":
        # closing says HOW it was closed (2026-12-02): a promise ("it will land in your queue") is not a delivery
        outcome = ("answered" if a.answered else f"delivered {a.delivered}" if a.delivered else "filed" if a.filed
                   else "ignored" if a.status == "ignored" else None)
        if not outcome:
            sys.exit("say how it was closed: --answered (he got his answer/confirmation in chat), --delivered <post ids> "
                     "(the drafts are in his review queue), --filed (files sorted). Not finished? de.py defer inbox <id> --plan \"<plan>\"")
        r = api("inbox-mark", ids=a.ids, status=a.status or "processed", outcome=outcome)
        if isinstance(r, dict) and (r.get("error") or r.get("http_error")):
            sys.exit(r.get("error") or r.get("body"))
    elif a.what == "edit":
        # 2026-12-02 audit: edit #12 (story #57) was closed with no redo ever sent, and #92 stayed "changes requested"
        # after its redo #96 was approved. de-api now closes an edit only when a redo (--replaces) exists, or with
        # --no-redo "<why>" (he cancelled it, or it needed no new draft); it also retires the old post and the note's inbox row.
        for i in a.ids:
            r = api("edit-done", id=i, no_redo=a.no_redo)
            if isinstance(r, dict) and (r.get("error") or r.get("http_error")):
                sys.exit(f"edit #{i}: {r.get('error') or r.get('body')}")
    elif a.what == "batch":
        for i in a.ids: api("batch-done", id=i)
    print("ok")


def cmd_defer(a):
    """Started but can't finish in this run (2026-12-02). The item stays waiting work: the dispatcher starts a fresh run
    for it as soon as this one ends. Put the plan in your notes too. At most twice per item, then do it or say what blocks it."""
    r = api("inbox-mark", ids=a.ids, status="deferred", outcome=f"deferred: {a.plan}"[:500])
    if isinstance(r, dict) and (r.get("error") or r.get("http_error")):
        sys.exit(r.get("error") or r.get("body"))
    print("deferred: the next run picks it up")


def cmd_transcribe(a):
    """Local Whisper, English mode, 30 s chunks (works on Hinglish; -l hi loops)."""
    import tempfile
    model = os.path.expanduser("~/Library/Application Support/Recordly/whisper/ggml-small.bin")
    tmp = tempfile.mkdtemp()
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", a.file, "-ar", "16000", "-ac", "1", "-f", "segment",
                    "-segment_time", "30", os.path.join(tmp, "c%03d.wav")], check=True)
    out = []
    for f in sorted(os.listdir(tmp)):
        r = subprocess.run(["whisper-cli", "-m", model, "-l", "en", "-nt", "-f", os.path.join(tmp, f)],
                           capture_output=True, text=True)
        out.append(r.stdout.strip())
    print("\n".join(x for x in out if x))


def cmd_render(a):
    """HTML -> PNG with chrome-headless-shell (local rendering only; no browsing, never the Chrome app)."""
    import browser  # chrome-headless-shell with a throwaway profile: no Dock icon, never touches Chrome's data
    if a.voice_skip:  # e.g. a card that only shows his own spoken words verbatim
        print(f"  voice check skipped: {a.voice_skip}", file=sys.stderr)
    else:
        e, w = voice_lint.lint(voice_lint.visible_text(open(a.html, encoding="utf-8").read()), "slide")
        msg = voice_lint.report(e, w, a.html)
        if msg:
            sys.exit(msg)
    browser.screenshot(a.html, os.path.abspath(a.out), a.w, a.h)
    print(a.out)


BRAIN_LOCK = os.path.join(HERE, "brain.lock")
BRAIN_STATE = os.path.join(HERE, "brain.state.json")
VAULT = dizzy_profile.BRAIN
BRAIN_MODEL = "claude-sonnet-5-5"  # Nihar's rule: editing, copy and captions run on Sonnet


def brain_running():
    try:
        pid = int(open(BRAIN_LOCK).read().strip())
        os.kill(pid, 0)
        return True
    except Exception:  # noqa: BLE001
        return False


TAKES = os.path.join(HERE, "state", "takes.json")
VIDEO_EXT = (".mp4", ".mov", ".m4v", ".mts")
AUDIO_EXT = (".m4a", ".mp3", ".wav", ".aac")  # voice memos dropped in Movies/DE Inbox -> voice-only reels (Telegram voice notes arrive via the inbox instead)


def _dur(path):
    """Length in seconds (video or audio), None if unknown."""
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                             capture_output=True, text=True, timeout=60).stdout.strip()
        return round(float(out), 1)
    except Exception:  # noqa: BLE001
        return None


def _mmss(sec):
    return f"{int(sec // 60)}:{int(sec % 60):02d}" if sec else "?"


def scan_takes():
    """Register new raw takes: files in Movies/DE Inbox (once they've stopped copying) and Telegram videos."""
    st = json.load(open(TAKES)) if os.path.exists(TAKES) else {}
    now = datetime.datetime.now().timestamp()
    found = []
    for root in (DUMP_DIR, INBOX_DIR):
        for dirpath, _, files in os.walk(root):
            for f in files:
                p = os.path.join(dirpath, f)
                ok_ext = VIDEO_EXT + (AUDIO_EXT if root == DUMP_DIR else ())
                if not f.lower().endswith(ok_ext) or p in st or f.startswith("yt-"):
                    continue
                if now - os.path.getmtime(p) < 120:  # still copying
                    continue
                st[p] = {"status": "new", "found": now, "size_mb": round(os.path.getsize(p) / 1048576, 1), "dur_s": _dur(p)}
                found.append(p)
    json.dump(st, open(TAKES, "w"), indent=1)
    return [p for p, v in st.items() if v["status"] == "new" and os.path.exists(p)]


# Every take he records becomes content (Nihar, 2026-12-02: "I don't want it to skip any take, even if it's lower
# than 2 minutes"). After 0175, a 33-min take "skipped" as a call recording and then reported as not existing, there is
# no skip. A take ends one of four ways, and the last three are proven by the code and reported to him:
#   edited    drafts made from it
#   broll     he says nothing in it (needs --words <words.json> with almost no words): filed to the B-roll library
#   unusable  the file is empty or broken (checked here: under 3 s, no streams, or under 1 MB)
#   held      he has to decide (an unfinished take another one replaces, unclear brief): parked, he gets the question
#   new       back in the queue
TAKE_END = ("edited", "broll", "unusable", "held", "new")
BROLL_MAX_WORDS = 25


def _broken(path):
    if not os.path.exists(path):
        return "the file is missing"
    if os.path.getsize(path) < 1_000_000:
        return f"{os.path.getsize(path) // 1000} KB file"
    d = _dur(path)
    if d is None:
        return "no readable audio or video"
    if d < 3:
        return f"{d:.1f} s long"
    return None


def cmd_takes(a):
    if a.mark:
        st = json.load(open(TAKES))
        key = os.path.abspath(os.path.expanduser(a.mark))
        if key not in st:  # a path written differently (relative, ~, another home dir): match by file name
            hits = [p for p in st if os.path.basename(p) == os.path.basename(key)]
            if len(hits) != 1:
                sys.exit(f"not a registered take: {a.mark} (run `de.py takes` and use a path it printed)")
            key = hits[0]
        rec, name = st[key], os.path.basename(key)
        if rec.get("dur_s") is None and os.path.exists(key):
            rec["dur_s"] = _dur(key)
        status = a.status
        if status == "skipped":
            sys.exit("there is no skip: every take he records becomes content. Use --status edited (drafts made), broll "
                     "(he says nothing in it: add --words), unusable (empty/broken file) or held (his decision needed).")
        if status == "broll":
            if not a.words or not os.path.exists(a.words):
                sys.exit("--status broll needs --words <words.json from editor.py words> to prove he says nothing in it")
            w = json.load(open(a.words))
            n = len(w if isinstance(w, list) else w.get("words", []))
            if n > BROLL_MAX_WORDS:
                sys.exit(f"{name}: {n} words spoken, so it is a take, not B-roll. Make content from it "
                         "(brain_prompt §5 / §5g); his voice only if someone else is on the call.")
            rec["words"] = n
        if status == "unusable":
            why = _broken(key)
            if not why:
                sys.exit(f"{name} plays fine ({_mmss(rec.get('dur_s'))}): it is not unusable. Make content from it.")
            rec["broken"] = why
        if status == "held" and not a.note:
            sys.exit('--status held needs --note "<the one question he has to answer>"')
        rec["status"], rec["note"] = status, a.note or rec.get("note", "")
        rec["marked"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        rec["notified"] = status in ("edited", "new")  # every other ending goes to him in the run's report
        json.dump(st, open(TAKES, "w"), indent=1)
        print("ok")
    elif a.notify:
        # one Telegram message per run listing every take that ended without drafts (cloud/finish.sh runs this)
        st = json.load(open(TAKES)) if os.path.exists(TAKES) else {}
        todo = [(p, v) for p, v in st.items() if v.get("status") in ("broll", "unusable", "held", "skipped") and not v.get("notified")]
        if not todo:
            return print("nothing to report")
        lines = []
        for p, v in todo:
            what = {"broll": f"B-roll, {v.get('words', 0)} words spoken; filed to the B-roll library",
                    "unusable": f"unusable ({v.get('broken', 'broken file')})",
                    "held": f"waiting for you: {v.get('note', '')}",
                    "skipped": "skipped"}[v["status"]]
            lines.append(f"• {os.path.basename(p)} ({_mmss(v.get('dur_s'))}): {what}")
            v["notified"] = True
        tg.send_text("🎞️ Takes with no drafts from this run:\n" + "\n".join(lines) +
                     "\nReply \"use <file name>\" for any of them and I'll make content from it.")
        json.dump(st, open(TAKES, "w"), indent=1)
        print(f"reported {len(todo)} take(s)")
    elif a.all or a.find:
        st = json.load(open(TAKES)) if os.path.exists(TAKES) else {}
        rows = sorted(st.items(), key=lambda kv: kv[1].get("found") or 0, reverse=True)
        q = (a.find or "").lower()
        for p, v in rows:
            line = (f"{os.path.basename(p)}  {_mmss(v.get('dur_s')) if v.get('dur_s') else str(v.get('size_mb', '?')) + ' MB'}"
                    f"  {v.get('status')}{'  · ' + v['note'] if v.get('note') else ''}"
                    f"  · found {datetime.datetime.fromtimestamp(v['found'], IST).strftime('%d %b') if v.get('found') else '?'}")
            if not q or q in line.lower():
                print(line)
        print("(Drive names differ once filed: match by the 4-digit DJI number, the date, the length, and the take records "
              "in the vault's Content Engine/Takes/.)")
    else:
        print(json.dumps(scan_takes(), indent=1))


def battery():
    """(on_battery, percent) from pmset; (False, None) on a desktop or if unknown."""
    try:
        out = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=5).stdout
    except Exception:  # noqa: BLE001
        return False, None
    m = re.search(r"(\d+)%", out)
    return "Battery Power" in out, int(m.group(1)) if m else None


def power_note():
    on_batt, pct = battery()
    if not on_batt or pct is None:
        return ""
    if pct < 40:
        return f"\n🔌 Your Mac is on battery at {pct}%: plug it in so this doesn't stop halfway (and keep the lid open)."
    return f"\n(On battery, {pct}%. Keep the lid open until it's done.)"


def keep_awake(pid):
    """Stop the Mac idle-sleeping while a job runs (closing the lid on battery still sleeps it)."""
    try:
        subprocess.Popen(["/usr/bin/caffeinate", "-i", "-w", str(pid)], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except Exception:  # noqa: BLE001
        pass


def start_job(prompt_file, label):
    """Launch one headless Sonnet job (only one at a time)."""
    os.makedirs(os.path.join(HERE, "logs"), exist_ok=True)
    env = {**os.environ, "PATH": "/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"}
    tok_file = os.path.join(CFG_DIR, "claude_token")
    if not os.path.exists(tok_file):
        return None
    env["CLAUDE_CODE_OAUTH_TOKEN"] = open(tok_file).read().strip()
    log = open(os.path.join(HERE, "logs", f"{label}-{datetime.datetime.now():%Y%m%d-%H%M}.log"), "w")
    cmd = ["/opt/homebrew/bin/claude", "-p", open(os.path.join(HERE, prompt_file)).read(),
           "--model", BRAIN_MODEL, "--permission-mode", "acceptEdits",
           "--allowedTools", "Bash", "Read", "Write", "Edit", "Glob", "Grep", "Skill",
           "--add-dir", HERE, os.path.expanduser("~/Movies/DE Inbox"), os.path.expanduser("~/Movies/DE Library")]
    proc = subprocess.Popen(cmd, cwd=VAULT, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                            start_new_session=True, env=env)
    open(BRAIN_LOCK, "w").write(str(proc.pid))
    keep_awake(proc.pid)
    print(f"{label} started (pid {proc.pid})")
    return proc.pid


def stamp(name, every_s):
    """True (and records now) if `name` last ran more than every_s seconds ago."""
    f = os.path.join(HERE, "state", "jobs.json")
    st = json.load(open(f)) if os.path.exists(f) else {}
    now = datetime.datetime.now().timestamp()
    if now - st.get(name, 0) < every_s:
        return False
    st[name] = now
    json.dump(st, open(f, "w"))
    return True


def cleanup_raw(days=14):
    """Raw takes → Mac Trash 14 days after the last piece made from them finished (Nihar's rule, 2026-11-23).
    Unused footage is never touched; DE Library is never touched."""
    if not os.path.exists(TAKES):
        return
    st = json.load(open(TAKES))
    edited = [p for p, v in st.items() if v["status"] == "edited" and os.path.exists(p)]
    if not edited:
        return
    rows = api("source-status", paths=edited)
    now = datetime.datetime.now(datetime.timezone.utc)
    trashed = []
    for r in rows if isinstance(rows, list) else []:
        last = datetime.datetime.fromisoformat(str(r["last"]).replace("Z", "+00:00")) if r.get("last") else None
        if r.get("open") or not last or now - last < datetime.timedelta(days=days):
            continue
        p = r["src"]
        if not p.startswith(DUMP_DIR) and not p.startswith(INBOX_DIR):
            continue  # only ever clears our own dump/inbox folders
        dest = os.path.join(os.path.expanduser("~/.Trash"), os.path.basename(p))
        if os.path.exists(dest):
            dest = dest + f".{int(now.timestamp())}"
        shutil.move(p, dest)
        st[p]["status"] = "trashed"
        trashed.append((os.path.basename(p), round(os.path.getsize(dest) / 1048576)))
    json.dump(st, open(TAKES, "w"), indent=1)
    if trashed:
        tg.send_text("🧹 Moved to the Mac's Trash (14 days after their last post): "
                     + ", ".join(f"{n} ({mb} MB)" for n, mb in trashed) + ". Recoverable from Trash until you empty it.")


def maybe_start_background_jobs():
    """When the brain has nothing to do: weekly research, then library tagging in batches."""
    if brain_running():
        return
    if datetime.datetime.now().weekday() == 6 and datetime.datetime.now().hour >= 8 and stamp("research", 6 * 86400):
        start_job("research_prompt.md", "research")
        return
    cat = os.path.join(LIBRARY_DIR, "catalog.json")
    if os.path.exists(cat) and any(not x.get("tags") for x in json.load(open(cat))) and stamp("tagging", 1800):
        start_job("tag_prompt.md", "tagging")


def maybe_start_brain():
    """Start a headless Sonnet run when there's work, at most once per hour for the same work."""
    p = api("pending")
    if not isinstance(p, dict):
        return
    work = {"inbox": [i["id"] for i in p.get("inbox", []) if i.get("type") != "video"],
            "picked": [b["id"] for b in p.get("picked", [])], "banked": [b["id"] for b in p.get("banked", [])],
            "edits": [e["id"] for e in p.get("edits", [])], "takes": scan_takes()}
    if not any(work.values()):
        maybe_start_background_jobs()
        return
    if brain_running():
        return
    sig = json.dumps(work, sort_keys=True)
    st = json.load(open(BRAIN_STATE)) if os.path.exists(BRAIN_STATE) else {}
    now = datetime.datetime.now().timestamp()
    if st.get("sig") == sig and now - st.get("at", 0) < 3600:
        return  # same work already attempted within the hour; don't loop
    json.dump({"sig": sig, "at": now}, open(BRAIN_STATE, "w"))
    os.makedirs(os.path.join(HERE, "logs"), exist_ok=True)
    log = open(os.path.join(HERE, "logs", f"brain-{datetime.datetime.now():%Y%m%d-%H%M}.log"), "w")
    cmd = ["/opt/homebrew/bin/claude", "-p", open(os.path.join(HERE, "brain_prompt.md")).read(),
           "--model", BRAIN_MODEL, "--permission-mode", "acceptEdits",
           "--allowedTools", "Bash", "Read", "Write", "Edit", "Glob", "Grep", "Skill",
           "--add-dir", HERE, os.path.expanduser("~/Movies/DE Inbox"), os.path.expanduser("~/Movies/DE Library")]
    env = {**os.environ, "PATH": "/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"}
    tok_file = os.path.join(CFG_DIR, "claude_token")  # long-lived token from `claude setup-token`
    if os.path.exists(tok_file):
        env["CLAUDE_CODE_OAUTH_TOKEN"] = open(tok_file).read().strip()
    else:
        tg.send_text("⚠️ The brain can't run yet: the Claude command-line tool on your Mac needs its long-lived login (claude setup-token).")
        return
    proc = subprocess.Popen(cmd, cwd=VAULT, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, start_new_session=True, env=env)
    open(BRAIN_LOCK, "w").write(str(proc.pid))
    keep_awake(proc.pid)
    print(f"brain started (pid {proc.pid}) for {sig}")
    # tell Nihar it's being worked on (headless runs are silent until they finish)
    bits = []
    kinds = {i["id"]: i.get("type") for i in p.get("inbox", [])}
    for iid in work["inbox"]:
        t = kinds.get(iid) or "message"
        bits.append(f"inbox #{iid} ({'voice note' if t == 'voice' else t})")
    if work["picked"]: bits.append(f"{len(work['picked'])} picked idea list(s)")
    if work["edits"]: bits.append(f"{len(work['edits'])} edit request(s)")
    if work["takes"]: bits.append(f"{len(work['takes'])} raw take(s)")
    if work["banked"]: bits.append("banked ideas")
    eta = "10–25 min" if (work["takes"] or work["picked"] or any(kinds.get(i) in ("voice", "audio") for i in work["inbox"])) else "2–5 min"
    try:
        tg.send_text(f"🧠 On it: {', '.join(bits)}. Results land here in about {eta} (reels take longest).{power_note()}")
    except Exception:  # noqa: BLE001 — a failed notice must never stop the brain
        pass


def cmd_list(a):
    rows = api("list")
    if isinstance(rows, dict):
        sys.exit(rows)
    for r in rows:
        t = datetime.datetime.fromisoformat(r["scheduled_at"].replace("Z", "+00:00")).astimezone(IST)
        flag = " DRY" if r.get("dry_run") else ""
        print(f"#{r['id']:<4} {t:%d %b %H:%M}  {r['platform'][:2]} {r['kind']:<10} {r['status']:<16}{flag} {r.get('label') or ''} {r.get('permalink') or ''} {r.get('last_error') or ''}")


def cmd_set_media(a):
    """A re-edited file for a post whose file was lost (needs_rerender): upload it and put the post back in its slot,
    still approved. For a carousel or story give every slide/frame in order."""
    qa_required(a.files, "reel")
    media = [upload(f) for f in a.files]   # upload() returns {"key", "type"}
    print(api("set-media", id=a.id, media=media))


def cmd_lost(a):
    """Posts whose file was lost before they posted: re-edit each from its raw take, then `de.py set-media <id> <file>`."""
    for r in api("lost-list") or []:
        src = ", ".join(os.path.basename(s) for s in (r.get("source_files") or []))
        print(f"#{r['id']} {r['kind']} {r.get('label') or ''} | variant {r.get('variant') or '-'} | take {src or '?'}")
        if r.get("hook"):
            print(f"    hook: {r['hook']}")
        if r.get("caption"):
            print(f"    caption: {r['caption'][:160].replace(chr(10), ' / ')}")


def cmd_cancel(a):
    r = api("cancel", id=a.id)
    print(r)
    for m in (r.get("media") or []):
        if api("key-in-use", key=m["key"], id=a.id).get("in_use"):
            print("  kept in R2 (another post uses it):", m["key"])
        else:
            print("  deleted from R2:", m["key"], r2.delete(m["key"])[0])


def cmd_events(a):
    for e in api("events", post_id=a.id, limit=30):
        print(e["at"][:19], f"#{e['post_id']}", e["level"], e["message"])


def cmd_routine_save(a):
    """After `pbpaste > ~/.config/distribution-engine/routine_token`: store {id, token} for the dispatcher."""
    tok = open(os.path.join(CFG_DIR, "routine_token")).read().strip()
    if not a.routine_id.startswith("trig_") or not tok.startswith("sk-ant-"):
        sys.exit("expected a trig_… id and an sk-ant-… token")
    p = os.path.join(CFG_DIR, "routine.json")
    open(p, "w").write(json.dumps({"id": a.routine_id, "token": tok}))
    os.chmod(p, 0o600)
    print(api("set-secret", name="routine", value=open(p).read()))


def cmd_cloud_env(a):
    """Pack the tokens the cloud runs need into ~/.config/distribution-engine/cloud.env (DE_SECRETS_B64=...).
    Paste that line into the cloud environment's Environment variables. Never printed."""
    import base64, io, tarfile
    home = os.path.expanduser("~")
    want = [os.path.join(CFG_DIR, f) for f in ("config.json", "meta_page_token", "telegram_token", "supabase_fn_key", "r2.json",
                                                "google_drive_token.json", "ghl_token", "ghl.json", "auphonic_token", "auphonic.json",
                                                "supabase_pat", "core_token")]  # last two: client installs only (self-update)
    want += [os.path.expanduser("~/.youtube-mcp/token.json"), os.path.expanduser("~/.youtube-mcp/client_secret.json")]
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        for f in want:
            if os.path.exists(f):
                t.add(f, arcname=os.path.relpath(f, home))
    b64 = base64.b64encode(buf.getvalue()).decode()
    out = os.path.join(CFG_DIR, "cloud.env")
    open(out, "w").write(f"DE_SECRETS_B64={b64}\n")
    os.chmod(out, 0o600)
    print(f"wrote {out} ({len(b64)} chars, {sum(os.path.exists(f) for f in want)} files). Open it and copy the whole line.")


def cmd_push_secrets(a):
    rd = lambda f: open(os.path.join(CFG_DIR, f)).read().strip()
    items = {
        "r2": rd("r2.json"),
        "telegram_token": rd("telegram_token"),
        "telegram_chat_id": json.load(open(os.path.join(CFG_DIR, "config.json")))["telegram_chat_id"],
    }
    if os.path.exists(os.path.join(CFG_DIR, "meta_page_token")):  # a CoolMerry client install has no Meta app
        items["meta_page_token"] = rd("meta_page_token")
    cfg = json.load(open(os.path.join(CFG_DIR, "config.json")))
    dt = os.path.join(CFG_DIR, "google_drive_token.json")
    if os.path.exists(dt) and cfg.get("drive_inbox"):
        cl = json.load(open(os.path.expanduser("~/.youtube-mcp/client_secret.json")))["installed"]
        items["google"] = json.dumps({"client_id": cl["client_id"], "client_secret": cl["client_secret"],
                                      "refresh_token": json.load(open(dt))["refresh_token"], "inbox": cfg["drive_inbox"]})
    rt = os.path.join(CFG_DIR, "routine.json")
    if os.path.exists(rt):
        items["routine"] = open(rt).read().strip()
    yt = os.path.expanduser("~/.youtube-mcp/token.json")
    if os.path.exists(yt):  # the YouTube uploader's OAuth token (cloud runs fetch it with secret-get)
        items["youtube"] = open(yt).read().strip()
    if os.path.exists(os.path.join(CFG_DIR, "gemini_key")):  # ghost-editor's B-roll checks (cloud runs fetch it with secret-get)
        items["gemini"] = rd("gemini_key")
    if os.path.exists(os.path.join(CFG_DIR, "epidemic_key")):  # Epidemic Sound MCP key: BGM (cloud runs fetch it with secret-get)
        items["epidemic"] = rd("epidemic_key")
    ao = os.path.expanduser("~/.config/ads-operator")  # ads-operator skill: only if Nihar saved them (never created here)
    if os.path.exists(os.path.join(ao, "meta_ads_token")):
        items["meta_ads"] = open(os.path.join(ao, "meta_ads_token")).read().strip()
    if os.path.exists(os.path.join(ao, "razorpay.json")):
        items["razorpay"] = open(os.path.join(ao, "razorpay.json")).read().strip()
    if os.path.exists(os.path.join(CFG_DIR, "ghl_token")) and os.path.exists(os.path.join(CFG_DIR, "ghl.json")):
        items["ghl"] = json.dumps(json.load(open(os.path.join(CFG_DIR, "ghl.json"))) | {"token": rd("ghl_token")})
    for name, value in items.items():
        r = api("set-secret", name=name, value=value)
        print(name, "->", "saved" if r.get("saved") else r)


def cmd_secret_get(a):
    """Cloud runs: fetch a vault secret that isn't in DE_SECRETS_B64 (allowlisted in de-api) into a 600 file. Never printed."""
    r = api("secret-get", name=a.name)
    if "value" not in r:
        sys.exit(f"secret-get {a.name}: {r.get('error') or r}")
    fd = os.open(a.out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.write(fd, (r["value"].strip() + "\n").encode())
    os.close(fd)
    print(f"{a.name} -> {a.out}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd", required=True)
    ig = s.add_parser("ig"); ig.add_argument("files", nargs="+")
    ig.add_argument("--kind", required=True, choices=["trial_reel", "reel", "story", "carousel"])
    ig.add_argument("--at", required=True); ig.add_argument("--caption"); ig.add_argument("--caption-file")
    ig.add_argument("--label"); ig.add_argument("--slug"); ig.add_argument("--cover")
    ig.add_argument("--collab", nargs="*"); ig.add_argument("--graduation", choices=["MANUAL", "SS_PERFORMANCE"])
    ig.add_argument("--no-feed", action="store_true"); ig.add_argument("--dry-run", action="store_true")
    ig.set_defaults(fn=cmd_ig)
    yt = s.add_parser("yt"); yt.add_argument("file")
    yt.add_argument("--kind", required=True, choices=["short", "long"]); yt.add_argument("--at", required=True)
    yt.add_argument("--title", required=True); yt.add_argument("--description"); yt.add_argument("--description-file")
    yt.add_argument("--tags"); yt.add_argument("--thumbnail"); yt.add_argument("--label"); yt.add_argument("--slug")
    yt.set_defaults(fn=cmd_yt)
    d = s.add_parser("draft"); d.add_argument("files", nargs="*")
    d.add_argument("--kind", required=True, choices=["trial_reel", "reel", "story", "carousel", "short", "long", "newsletter"])
    d.add_argument("--source", nargs="*", help="raw files this piece was made from (for the 14-day cleanup)")
    d.add_argument("--storyboard", help="storyboard.py image, sent under the preview (B-roll reels)")
    d.add_argument("--shots", help="shots.json the storyboard was built from (kept on the post for edits)")
    d.add_argument("--at", help="fixed time; omit to take the next free slot when approved")
    d.add_argument("--caption"); d.add_argument("--caption-file"); d.add_argument("--label"); d.add_argument("--slug")
    d.add_argument("--title"); d.add_argument("--description"); d.add_argument("--description-file"); d.add_argument("--tags")
    d.add_argument("--dry-run", action="store_true")
    d.add_argument("--replaces", type=int, help="the old post id this redo replaces (after an edit note)")
    d.add_argument("--audience", help="newsletters: engaged30 (default) | all | tag:<name>")
    d.add_argument("--dm", help='comment-to-DM once live: "KEYWORD[,KEYWORD2] | DM text | https://link" (Instagram only)')
    d.add_argument("--dm-followers-only", action="store_true", help="only send the link to people who follow")
    d.set_defaults(fn=cmd_draft)
    rl = s.add_parser("reel", help="one idea as ONE review card: one reel, or up to 3 entirely different versions "
                      "(trial reels a day apart; the best goes to the feed)")
    rl.add_argument("files", nargs="+", help="one video, or 2-3 versions of the idea that are different videos")
    rl.add_argument("--hooks", nargs="*", help="each version's spoken hook line (one per file)")
    rl.add_argument("--words", nargs="*", help="versions: words.json of each FINAL render (editor.py words), one per file")
    rl.add_argument("--looks", nargs="*", help='versions: each one\'s look, e.g. "Layercut, gold captions, punch-ins"')
    rl.add_argument("--music", nargs="*", help="versions: each one's music track (file name or Instagram audio id)")
    rl.add_argument("--captions", nargs="*", help="versions: each one's caption (text or a file), one per file")
    rl.add_argument("--source", nargs="*"); rl.add_argument("--storyboard"); rl.add_argument("--shots")
    rl.add_argument("--caption"); rl.add_argument("--caption-file"); rl.add_argument("--label"); rl.add_argument("--slug")
    rl.add_argument("--yt-title", help="YouTube Shorts title for the winner (default: first caption line)")
    rl.add_argument("--no-short", action="store_true", help="winner goes to the Instagram feed only")
    rl.add_argument("--dm"); rl.add_argument("--dm-followers-only", action="store_true"); rl.add_argument("--dry-run", action="store_true")
    rl.add_argument("--replaces", type=int, help="the old family's id (variant A) this redo replaces")
    rl.add_argument("--ig-audio", nargs="*", help="C=<audio id>[:<music vol>][@A]: that variant (voice-only file) gets "
                    "Instagram's own music; @A = its twin with Drive BGM, used for the YouTube Short if it wins")
    rl.set_defaults(fn=cmd_reel)
    ls = s.add_parser("learnstats", help="weekly learning review data"); ls.add_argument("--days", type=int, default=7)
    ls.set_defaults(fn=cmd_learnstats)
    sc = s.add_parser("schedule", help="his posting schedule: list | add | remove | move (only when he asks)")
    sc.add_argument("op", nargs="?", default="list", choices=["list", "add", "remove", "move"])
    sc.add_argument("--platform", choices=["instagram", "youtube", "email"]); sc.add_argument("--kind")
    sc.add_argument("--at", help="HH:MM IST"); sc.add_argument("--id", type=int)
    sc.add_argument("--days", help="Mon,Wed,Fri or daily (default for add: daily; for move: unchanged)")
    sc.set_defaults(fn=cmd_schedule)
    gp = s.add_parser("gaps", help="empty slots in the next days + what's waiting"); gp.add_argument("--days", type=int, default=3)
    gp.set_defaults(fn=cmd_gaps)
    dm = s.add_parser("dm", help="comment-to-DM rules"); dm.add_argument("action", choices=["list", "add", "stop", "tick"])
    dm.add_argument("--media"); dm.add_argument("--rule", type=int); dm.add_argument("--spec")
    dm.add_argument("--followers-only", action="store_true")
    dm.add_argument("--trigger", choices=["comment", "dm"], default="comment", help="dm = keyword in a DM or story reply")
    dm.add_argument("--hours", type=float, help="switch the rule off after this many hours"); dm.set_defaults(fn=cmd_dm)
    wk = s.add_parser("worker"); wk.add_argument("--cloud", action="store_true"); wk.set_defaults(fn=cmd_worker)
    rn = s.add_parser("runner", help="who runs the heavy work"); rn.add_argument("mode", choices=["mac", "cloud"]); rn.set_defaults(fn=cmd_runner)
    cl = s.add_parser("cloud", help="cloud run bookkeeping"); cl.add_argument("op", choices=["start", "done", "fail", "beat"]); cl.add_argument("--note", default="")
    cl.set_defaults(fn=lambda a: print(api("cloud", op=a.op, note=a.note)))
    s.add_parser("pending").set_defaults(fn=cmd_pending)
    i = s.add_parser("ideas"); i.add_argument("--inbox", nargs="*", type=int, default=[]); i.add_argument("--file", required=True); i.set_defaults(fn=cmd_ideas)
    y = s.add_parser("say"); y.add_argument("text", nargs="+"); y.add_argument("--video", action="append", help="send this video first (repeatable)")
    y.set_defaults(fn=cmd_say)
    ch = s.add_parser("chat", help="the recent conversation with Nihar"); ch.add_argument("--hours", type=int, default=72)
    ch.add_argument("-n", type=int, default=80); ch.set_defaults(fn=cmd_chat)
    nt = s.add_parser("notes", help="Dizzy's notes between runs"); nt.add_argument("op", choices=["get", "set"], nargs="?", default="get")
    nt.add_argument("text", nargs="*"); nt.add_argument("--file"); nt.set_defaults(fn=cmd_notes)
    hd = s.add_parser("heard", help="attach a voice-note transcript to the chat log"); hd.add_argument("message_id", type=int)
    hd.add_argument("text", nargs="+"); hd.set_defaults(fn=cmd_heard)
    dn = s.add_parser("done"); dn.add_argument("what", choices=["inbox", "edit", "batch"]); dn.add_argument("ids", nargs="+", type=int)
    dn.add_argument("--status", choices=["processed", "ignored"]); dn.add_argument("--answered", action="store_true")
    dn.add_argument("--delivered", help="post ids now in his review queue, e.g. 141,142"); dn.add_argument("--filed", action="store_true")
    dn.add_argument("--no-redo", help='edits only: why no new draft was sent (he withdrew it, it needed no change)')
    dn.set_defaults(fn=cmd_done)
    df = s.add_parser("defer", help="started but can't finish this run: the dispatcher starts a fresh run for it")
    df.add_argument("what", choices=["inbox"]); df.add_argument("ids", nargs="+", type=int); df.add_argument("--plan", required=True)
    df.set_defaults(fn=cmd_defer)
    pc = s.add_parser("promise-check", help="finish.sh: reopen items closed --answered whose reply promised a draft")
    pc.set_defaults(fn=lambda a: print(api("promise-check")))
    t = s.add_parser("transcribe"); t.add_argument("file"); t.set_defaults(fn=cmd_transcribe)
    tk = s.add_parser("takes"); tk.add_argument("--mark")
    tk.add_argument("--status", choices=list(TAKE_END) + ["skipped"], default="edited", help="skipped is refused: there is no skip")
    tk.add_argument("--words", help="words.json of the take (required for --status broll)")
    tk.add_argument("--note", help="what the take is; for held, the one question he has to answer")
    tk.add_argument("--notify", action="store_true", help="send him one message listing takes that ended without drafts")
    tk.add_argument("--all", action="store_true", help="every take ever registered, newest first, with length and status")
    tk.add_argument("--find", help="like --all, filtered by text (DJI number, status, note)")
    tk.set_defaults(fn=cmd_takes)
    rn = s.add_parser("render"); rn.add_argument("html"); rn.add_argument("out"); rn.add_argument("w", type=int); rn.add_argument("h", type=int)
    rn.add_argument("--voice-skip", metavar="WHY", help="not copy (e.g. his own words verbatim): skip the voice check, say why")
    rn.set_defaults(fn=cmd_render)
    s.add_parser("list").set_defaults(fn=cmd_list)
    au = s.add_parser("audience", help="who a queued newsletter goes to"); au.add_argument("id", type=int)
    au.add_argument("audience"); au.set_defaults(fn=cmd_audience)
    md = s.add_parser("media", help="recent Instagram posts"); md.add_argument("-n", type=int, default=12); md.set_defaults(fn=cmd_media)
    c = s.add_parser("cancel"); c.add_argument("id", type=int); c.set_defaults(fn=cmd_cancel)
    lo = s.add_parser("lost", help="posts whose file was lost before posting (re-edit them)"); lo.set_defaults(fn=cmd_lost)
    sm = s.add_parser("set-media", help="re-edited file(s) for a post whose file was lost: back in its slot, still approved")
    sm.add_argument("id", type=int); sm.add_argument("files", nargs="+"); sm.set_defaults(fn=cmd_set_media)
    e = s.add_parser("events"); e.add_argument("id", type=int, nargs="?"); e.set_defaults(fn=cmd_events)
    s.add_parser("push-secrets").set_defaults(fn=cmd_push_secrets)
    sg = s.add_parser("secret-get", help="cloud: fetch an allowlisted vault secret into a file"); sg.add_argument("name"); sg.add_argument("out")
    sg.set_defaults(fn=cmd_secret_get)
    s.add_parser("cloud-env", help="pack tokens for the cloud environment").set_defaults(fn=cmd_cloud_env)
    rs = s.add_parser("routine-save", help="save the cloud routine id + token (token read from the clipboard file)")
    rs.add_argument("routine_id"); rs.set_defaults(fn=cmd_routine_save)
    a = p.parse_args(); a.fn(a)



if __name__ == "__main__":
    main()
