"""Epidemic Sound background music for Dizzy, through Epidemic's own MCP server (Nihar's subscription, his MCP
Server API key). Music is picked by the topic's mood, energy and vibe, and cut to the reel's exact length by
Epidemic's own track editor, so it ends on a real ending instead of a fade.

  python3 -I tools/audio/epidemic.py check                        # key + connection + tool list (cached to cloud/epidemic_tools.json)
  python3 -I tools/audio/epidemic.py music "<mood, energy, tempo, genre, instruments, no vocals>" [--n 6]
  python3 -I tools/audio/epidemic.py get <recording id> [--len <seconds>]   # download; --len = edit to that length
  python3 -I tools/audio/epidemic.py sfx "<sound>" [--n 6] / get-sfx <id>
  python3 -I tools/audio/epidemic.py call <Tool> '<json args>'    # anything else the server offers
  python3 -I tools/audio/epidemic.py stock                         # Mac, daily: refresh the mood library in R2
  python3 -I tools/audio/epidemic.py stock-get <mood> [--len <s>]  # cloud fallback: a stocked track for that mood

Key: ~/.config/distribution-engine/epidemic_key (saved by Nihar). Cloud runs fetch it from the vault
(`de.py secret-get epidemic`). Epidemic may show cloud machines a bot check: then `music` says so and the run uses
`stock-get` (tracks the Mac stocks in R2 every day, one folder per mood). Files land in
~/Movies/DE Library/Music/epidemic/ with a .json sidecar. Epidemic music needs no credit line (his subscription
licenses it for his channels); don't put Epidemic tracks in anything published outside his own channels.
"""
import json, os, re, shutil, subprocess, sys, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
URL = "https://www.epidemicsound.com/a/mcp-service/mcp"
KEYS = [os.path.expanduser("~/.config/distribution-engine/epidemic_key"), os.path.join(ROOT, ".secrets", "epidemic_key")]
OUT = os.path.expanduser("~/Movies/DE Library/Music/epidemic")
TOOLS_CACHE = os.path.join(ROOT, "cloud", "epidemic_tools.json")
STOCK = os.path.join(ROOT, "cloud", "epidemic_stock.json")
PROTO = "2025-06-18"

# The mood library the Mac keeps stocked (cloud fallback). name: the brief Epidemic's search gets.
MOODS = {
    "calm-reflective":   "calm reflective ambient piano, low energy, slow tempo, no vocals, for a thoughtful story",
    "warm-inspiring":    "warm inspiring hopeful acoustic and soft piano, medium energy, no vocals",
    "confident-driving": "confident driving modern beat, steady groove, medium-high energy, business motivation, no vocals",
    "upbeat-positive":   "upbeat positive bright pop beat, high energy, feel-good, no vocals",
    "dark-tension":      "dark tense minimal pulse, suspense, problem or villain, medium energy, no vocals",
    "curious-mystery":   "curious mysterious playful plucks, intrigue, low-medium energy, no vocals, for a hook",
    "epic-triumphant":   "epic triumphant cinematic build, big win, high energy, no vocals",
    "playful-quirky":    "playful quirky light percussion and pizzicato, fun, medium energy, no vocals",
    "emotional-story":   "emotional heartfelt strings and piano, personal story, low energy, no vocals",
    "focused-minimal":   "focused minimal electronic, clean tech explainer, medium-low energy, no vocals",
    "hype-energetic":    "hype energetic trap or electronic, fast, very high energy, montage, no vocals",
    "lofi-chill":        "lofi chill hip hop beat, relaxed, low energy, no vocals",
}
STOCK_PER = 3


def key():
    for p in KEYS:
        if os.path.exists(p):
            k = open(p).read().strip()
            if k:
                return k
    sys.exit("no Epidemic key: Nihar saves it with  pbpaste > ~/.config/distribution-engine/epidemic_key"
             " (cloud: python3 -I de.py secret-get epidemic .secrets/epidemic_key)")


class Client:
    def __init__(self):
        self.k, self.sid, self.n = key(), None, 0

    def _post(self, msg):
        h = {"Authorization": f"Bearer {self.k}", "Content-Type": "application/json",
             "Accept": "application/json, text/event-stream", "User-Agent": "dizzy/1.0"}
        if self.sid:
            h["Mcp-Session-Id"], h["MCP-Protocol-Version"] = self.sid, PROTO
        req = urllib.request.Request(URL, json.dumps(msg).encode(), h, method="POST")
        try:
            r = urllib.request.urlopen(req, timeout=180)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "ignore")
            if e.code == 401:
                sys.exit("Epidemic said 401: the key is wrong, expired (keys last a year) or not an MCP Server key")
            if "<html" in body.lower():
                sys.exit("BOT-CHECK: Epidemic blocked this machine (cloud IP). Use: epidemic.py stock-get <mood>")
            sys.exit(f"Epidemic HTTP {e.code}: {body[:300]}")
        self.sid = r.headers.get("Mcp-Session-Id") or self.sid
        raw = r.read().decode("utf-8", "ignore")
        if "<html" in raw[:500].lower():
            sys.exit("BOT-CHECK: Epidemic blocked this machine (cloud IP). Use: epidemic.py stock-get <mood>")
        if "text/event-stream" in (r.headers.get("Content-Type") or ""):
            datas = [ln[5:].strip() for ln in raw.splitlines() if ln.startswith("data:")]
            msgs = [json.loads(d) for d in datas if d]
            return next((m for m in msgs if "result" in m or "error" in m), msgs[-1] if msgs else {})
        return json.loads(raw) if raw.strip() else {}

    def rpc(self, method, params=None):
        self.n += 1
        m = self._post({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}})
        if "error" in m:
            sys.exit(f"Epidemic {method}: {m['error']}")
        return m.get("result", {})

    def open(self):
        self.rpc("initialize", {"protocolVersion": PROTO, "capabilities": {},
                                "clientInfo": {"name": "dizzy", "version": "1.0"}})
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return self

    def call(self, tool, args):
        res = self.rpc("tools/call", {"name": tool, "arguments": args})
        if res.get("isError"):
            sys.exit(f"{tool} failed: {text_of(res)[:500]}")
        return res


def text_of(res):
    return "\n".join(c.get("text", "") for c in res.get("content", []) if c.get("type") == "text")


def data_of(res):
    """The tool's JSON: structuredContent, else the text content parsed as JSON, else the text."""
    if res.get("structuredContent") is not None:
        return res["structuredContent"]
    t = text_of(res)
    try:
        return json.loads(t)
    except ValueError:
        return t


def tools(c=None, refresh=False):
    if not refresh and os.path.exists(TOOLS_CACHE):
        return json.load(open(TOOLS_CACHE))
    c = c or Client().open()
    ts = {t["name"]: {"description": t.get("description", "")[:400], "input": t.get("inputSchema", {})}
          for t in c.rpc("tools/list").get("tools", [])}
    json.dump(ts, open(TOOLS_CACHE, "w"), indent=1)
    return ts


def props(tool):
    return (tools().get(tool, {}).get("input") or {}).get("properties", {})


def pick_arg(tool, *hints, kind="string"):
    """The tool's parameter name that best matches the hints (schemas are read live, not assumed)."""
    ps = props(tool)
    for h in hints:
        for name, s in ps.items():
            if h.lower() == name.lower() and (s.get("type") in (kind, None) or kind is None):
                return name
    for h in hints:
        for name, s in ps.items():
            if h.lower() in name.lower() and (s.get("type") in (kind, None) or kind is None):
                return name
    return None


def walk(o):
    if isinstance(o, dict):
        yield o
        for v in o.values():
            yield from walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from walk(v)


def items(data):
    """Track-like dicts in a search result (anything with an id and a title)."""
    out = []
    for d in walk(data):
        if isinstance(d, dict) and any(k in d for k in ("id", "recordingId", "trackId")) and \
                any(k in d for k in ("title", "name")):
            out.append(d)
    return out


def brief(d):
    g = lambda *ks: next((d[k] for k in ks if d.get(k) not in (None, "", [])), None)
    secs = g("durationMs", "length", "duration")
    if isinstance(secs, (int, float)) and secs > 1000:
        secs = round(secs / 1000)
    moods = g("moods", "mood")
    if isinstance(moods, list):
        moods = ", ".join(m.get("name", str(m)) if isinstance(m, dict) else str(m) for m in moods[:4])
    genres = g("genres", "genre")
    if isinstance(genres, list):
        genres = ", ".join(x.get("name", str(x)) if isinstance(x, dict) else str(x) for x in genres[:3])
    return {"id": g("id", "recordingId", "trackId"), "title": g("title", "name"), "bpm": g("bpm"),
            "seconds": secs, "moods": moods, "genres": genres, "energy": g("energyLevel", "energy")}


def search(c, tool, q, n):
    qa = pick_arg(tool, "query", "searchTerm", "term", "text", "prompt", "description", "q")
    args = {qa or "query": q}
    la = pick_arg(tool, "limit", "first", "pageSize", "size", "count", kind="integer")
    if la:
        args[la] = n
    return [brief(d) for d in items(data_of(c.call(tool, args)))][:n]


def first_url(data):
    for d in walk(data):
        for v in (d.values() if isinstance(d, dict) else []):
            if isinstance(v, str) and v.startswith("https://") and re.search(r"(mp3|wav|m4a|aac|download|audio)", v, re.I):
                return v
    t = data if isinstance(data, str) else json.dumps(data)
    m = re.search(r"https://[^\s\"'<>]+", t)
    return m.group(0) if m else None


def save_url(url, name, meta):
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, name)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "dizzy/1.0"}), timeout=300) as r, \
            open(path + ".part", "wb") as f:
        shutil.copyfileobj(r, f)
    os.rename(path + ".part", path)
    if not os.path.splitext(path)[1]:
        kind = subprocess.run(["file", "-b", "--mime-type", path], capture_output=True, text=True).stdout.strip()
        ext = {"audio/mpeg": ".mp3", "audio/x-wav": ".wav", "audio/wav": ".wav", "audio/mp4": ".m4a"}.get(kind, ".mp3")
        os.rename(path, path + ext)
        path += ext
    json.dump(dict(meta, license="Epidemic Sound (Nihar's subscription); no credit line needed on his channels"),
              open(path + ".json", "w"), indent=1)
    return path


def rec_args(tool, rid):
    a = pick_arg(tool, "recordingId", "trackId", "id") or "recordingId"
    return {a: rid}


def get(c, rid, length=None):
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", str(rid))[:24]
    if length:
        ea = rec_args("EditRecording", rid)
        ea[pick_arg("EditRecording", "targetDurationMs", kind="integer") or "targetDurationMs"] = int(length * 1000)
        job = data_of(c.call("EditRecording", ea))
        jid = next((d.get("jobId") or d.get("id") for d in walk(job) if isinstance(d, dict)
                    and (d.get("jobId") or d.get("id"))), None)
        if not jid:
            sys.exit(f"EditRecording gave no job id: {str(job)[:300]}")
        ja = pick_arg("PollEditRecordingJob", "jobId", "id") or "jobId"
        for _ in range(60):
            st = data_of(c.call("PollEditRecordingJob", {ja: jid}))
            s = json.dumps(st)
            if "COMPLETED" in s:
                eid = next((d.get("editId") for d in walk(st) if isinstance(d, dict) and d.get("editId")), None)
                if not eid:
                    eid = next((d.get("id") for d in walk(st) if isinstance(d, dict) and d.get("id") and d.get("id") != jid), None)
                da = {pick_arg("DownloadRecordingEdit", "jobId") or "jobId": jid,
                      pick_arg("DownloadRecordingEdit", "editId") or "editId": eid}
                url = first_url(data_of(c.call("DownloadRecordingEdit", da)))
                if not url:
                    sys.exit("DownloadRecordingEdit gave no link")
                return save_url(url, f"{slug}-{int(length)}s", {"id": rid, "edited_to_s": length})
            if "FAILED" in s:
                print(f"edit FAILED ({s[:200]}); downloading the full track instead", file=sys.stderr)
                break
            time.sleep(5)
        else:
            print("edit still running after 5 min; downloading the full track instead", file=sys.stderr)
    url = first_url(data_of(c.call("DownloadRecording", rec_args("DownloadRecording", rid))))
    if not url:
        sys.exit("DownloadRecording gave no link")
    return save_url(url, slug, {"id": rid})


def stock():
    """Mac only: keep STOCK_PER full tracks per mood in R2 (music/epidemic/<mood>/) for cloud runs Epidemic blocks."""
    sys.path.insert(0, ROOT)
    import r2  # noqa: E402
    c = Client().open()
    tools(c, refresh=True)
    have = json.load(open(STOCK)) if os.path.exists(STOCK) else {}
    for mood, q in MOODS.items():
        cur = have.get(mood, [])
        if len(cur) >= STOCK_PER:
            continue
        for t in search(c, "SearchRecordings", q, 8):
            if len(cur) >= STOCK_PER or any(x["id"] == t["id"] for x in cur):
                continue
            if t.get("seconds") and not 60 <= t["seconds"] <= 300:
                continue
            p = get(c, t["id"])
            k = f"music/epidemic/{mood}/{os.path.basename(p)}"
            r2.put(p, k)
            cur.append(dict(t, key=k, local=p))
        have[mood] = cur
        print(f"{mood}: {len(cur)} stocked")
    json.dump(have, open(STOCK, "w"), indent=1)


def stock_get(mood, length=None):
    sys.path.insert(0, ROOT)
    import r2  # noqa: E402
    have = json.load(open(STOCK)) if os.path.exists(STOCK) else {}
    if mood not in have or not have[mood]:
        sys.exit(f"no stock for {mood!r}; moods: {', '.join(have) or 'none yet'} (fallback: audio_fetch.py music)")
    t = min(have[mood], key=lambda x: abs((x.get("seconds") or 120) - (length or 120)))
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, os.path.basename(t["key"]))
    if not os.path.exists(p):
        urllib.request.urlretrieve(r2.presign("GET", t["key"], 3600), p)
    json.dump(dict(t, license="Epidemic Sound (Nihar's subscription)"), open(p + ".json", "w"), indent=1)
    print(p)
    if length:
        print(f"full track ({t.get('seconds')} s): set bgm_in to a strong section and let the editor fade it out")


def flag(a, name, default=None, cast=str):
    return cast(a[a.index(name) + 1]) if name in a else default


if __name__ == "__main__":
    a = sys.argv[1:]
    cmd = a[0] if a else ""
    if cmd == "check":
        c = Client().open()
        ts = tools(c, refresh=True)
        print(f"Epidemic connected: {len(ts)} tools ({', '.join(ts)}) -> {TOOLS_CACHE}")
    elif cmd in ("music", "sfx"):
        tool = "SearchRecordings" if cmd == "music" else "SearchSoundEffects"
        for t in search(Client().open(), tool, a[1], flag(a, "--n", 6, int)):
            print(json.dumps(t, ensure_ascii=False))
    elif cmd == "get":
        print(get(Client().open(), a[1], flag(a, "--len", None, float)))
    elif cmd == "get-sfx":
        c = Client().open()
        url = first_url(data_of(c.call("DownloadSoundEffect", rec_args("DownloadSoundEffect", a[1]))))
        print(save_url(url, "sfx-" + re.sub(r"[^a-zA-Z0-9]+", "-", a[1])[:24], {"id": a[1]}))
    elif cmd == "call":
        print(json.dumps(data_of(Client().open().call(a[1], json.loads(a[2]) if len(a) > 2 else {})),
                         indent=1, ensure_ascii=False)[:6000])
    elif cmd == "stock":
        stock()
    elif cmd == "stock-get":
        stock_get(a[1], flag(a, "--len", None, float))
    else:
        sys.exit(__doc__)
