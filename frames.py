"""Frame strips for tagging: N frames spread across a Drive video, pulled with HTTP range requests (no full download).

  python3 -I frames.py strips <ids.json> <out_dir> [--n 6] [--jobs 8]
      ids.json: [{"id": ..., "seconds": ..., "type": "video"|"image", "name": ...}, ...]
      writes <out_dir>/<id>.jpg and <out_dir>/manifest.json (id, name, seconds, strip, times, error)

Why: Drive's own thumbnail is ONE frame, so a 28-minute talking-head take got tagged "empty cafe corner" (2026-11-28)
and ended up as B-roll. Tags now come from frames across the whole clip.
"""
import concurrent.futures, json, os, subprocess, sys, threading, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drive  # noqa: E402

_tok = {"t": None, "at": 0.0}
_lock = threading.Lock()


def token():
    with _lock:
        if not _tok["t"] or time.time() - _tok["at"] > 2400:
            _tok["t"], _tok["at"] = drive.access_token(), time.time()
        return _tok["t"]


def strip(item, out_dir, n=6, h=360):
    out = os.path.join(out_dir, f"{item['id']}.jpg")
    rec = {"id": item["id"], "name": item.get("name"), "seconds": item.get("seconds"), "strip": out}
    if os.path.exists(out):
        return rec | {"times": item.get("times")}
    url = f"{drive.API}/files/{item['id']}?alt=media&supportsAllDrives=true"
    hdr = f"Authorization: Bearer {token()}\r\n"
    try:
        if item.get("type") == "image":
            cmd = ["ffmpeg", "-v", "error", "-y", "-headers", hdr, "-i", url, "-vf", f"scale=-2:{h * 2}", "-frames:v", "1", out]
            times = []
        else:
            dur = float(item.get("seconds") or 0)
            if dur <= 0:
                raise RuntimeError("no duration")
            k = n if dur >= 6 else max(2, int(dur))
            times = [round(dur * (i + 0.5) / k, 2) for i in range(k)]
            ins, f = [], ""
            for i, ts in enumerate(times):
                ins += ["-headers", hdr, "-rw_timeout", "60000000", "-reconnect", "1", "-reconnect_streamed", "1",
                        "-reconnect_delay_max", "10", "-ss", f"{ts:.2f}", "-i", url]  # a stalled Drive read fails fast instead of hanging for hours
                f += f"[{i}:v]scale=-2:{h},setsar=1,format=yuv420p[v{i}];"
            f += "".join(f"[v{i}]" for i in range(k)) + f"hstack=inputs={k}[o]"
            cmd = ["ffmpeg", "-v", "error", "-y", *ins, "-filter_complex", f, "-map", "[o]", "-frames:v", "1", "-q:v", "4", out]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=1200)
        except subprocess.TimeoutExpired:
            raise RuntimeError("timed out after 20 min")
        if r.returncode != 0 or not os.path.exists(out):
            raise RuntimeError((r.stderr or "ffmpeg failed")[-200:])
        return rec | {"times": times}
    except Exception as e:  # noqa: BLE001
        return rec | {"error": str(e)[:200]}


def strips(ids_file, out_dir, n=6, jobs=8):
    os.makedirs(out_dir, exist_ok=True)
    items = json.load(open(ids_file))
    man_path = os.path.join(out_dir, "manifest.json")
    done = {m["id"]: m for m in json.load(open(man_path))} if os.path.exists(man_path) else {}
    todo = [x for x in items if x["id"] not in done or done[x["id"]].get("error")]
    t0 = time.time()
    with concurrent.futures.ThreadPoolExecutor(jobs) as ex:
        for i, rec in enumerate(ex.map(lambda x: strip(x, out_dir, n), todo), 1):
            done[rec["id"]] = rec
            if i % 10 == 0 or i == len(todo):
                json.dump(list(done.values()), open(man_path, "w"))
                errs = sum(1 for m in done.values() if m.get("error"))
                print(f"{i}/{len(todo)} strips, {errs} errors, {time.time() - t0:.0f}s", flush=True)
    json.dump(list(done.values()), open(man_path, "w"))


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "strips":
        opt = lambda k, d: type(d)(a[a.index(k) + 1]) if k in a else d
        strips(a[1], a[2], opt("--n", 6), opt("--jobs", 8))
